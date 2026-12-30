# app/services/review_service.py
"""合同审查服务

流程（全部基于 day03 结构化输出 + day05/day06 RAG + Chroma）：
1. 从 Chroma contracts 集合取出合同条款
2. 条款抽取：ChatPromptTemplate | ChatOpenAI.with_structured_output(ClauseExtractionResult)
3. 每条条款到 Chroma regulations 集合检索法规/审查规则依据
4. 分批风险识别：结合检索到的依据，with_structured_output(RiskReviewBatch)
5. 后端按依据编号把引用映射为真实的 LegalBasis，重新编号并生成报告落盘 JSON
"""
import json
import re
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.config import config
from app.prompts.system_prompts import (
    CLAUSE_EXTRACTION_HUMAN,
    CLAUSE_EXTRACTION_SYSTEM,
    MISSING_CLAUSE_DESCRIPTIONS,
    MISSING_CLAUSE_SUGGESTIONS,
    RISK_REVIEW_HUMAN,
    RISK_REVIEW_SYSTEM,
)
from app.rag.knowledge_base import RegulationKnowledgeBase
from app.rag.vector_store import VectorStore
from app.schemas.review import (
    RISK_CATEGORIES,
    ClauseExtractionResult,
    ClauseInfo,
    LegalBasis,
    ReviewReport,
    RiskItem,
    RiskReviewBatch,
)

_CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


def _cn_to_int(text: str) -> Optional[int]:
    """中文数字（一~九十九）转整数"""
    if not text:
        return None
    if text.isdigit():
        return int(text)
    if "十" not in text:
        if len(text) == 1 and text in _CN_DIGITS:
            return _CN_DIGITS[text]
        return None
    parts = text.split("十")
    if len(parts) != 2:
        return None
    tens = _CN_DIGITS.get(parts[0], 1) if parts[0] else 1
    ones = _CN_DIGITS.get(parts[1], 0) if parts[1] else 0
    return tens * 10 + ones


def _clause_key(clause_no: str) -> str:
    """把条款号归一化成可比较的 key（第1条 / 第一条 / 第一条 合同主体 / 1 都归一为 '1'）"""
    s = re.sub(r"\s+", "", clause_no or "")
    match = re.match(r"^第([零〇一二两三四五六七八九十\d\.]+)条", s)
    if match:
        inner = match.group(1)
        if inner.isdigit():
            return str(int(inner))
        num = _cn_to_int(inner)
        return str(num) if num is not None else inner
    if s.isdigit():
        return str(int(s))
    return s


def _truncate(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "……"


class ReviewService:
    """合同审查服务：条款抽取 + 依据检索 + 风险识别 + 修改建议"""

    BATCH_SIZE = 4
    LEVEL_ORDER = {"高": 0, "中": 1, "低": 2}

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        temperature: float | None = None,
    ):
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.temperature = config.DEFAULT_TEMPERATURE if temperature is None else temperature

        # Chroma：合同条款库 + 法规依据库
        self.contract_store = VectorStore(config.CONTRACTS_COLLECTION)
        self.regulation_store = VectorStore(config.REGULATIONS_COLLECTION)
        self.kb = RegulationKnowledgeBase()
        self.reports_dir = Path(config.REPORTS_DIR)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        # Prompt 模板（参考 day03 LangChain 笔记）
        self.extract_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", CLAUSE_EXTRACTION_SYSTEM),
                ("human", CLAUSE_EXTRACTION_HUMAN),
            ]
        )
        self.risk_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", RISK_REVIEW_SYSTEM),
                ("human", RISK_REVIEW_HUMAN),
            ]
        )

        # 启动时确保依据库已向量化入 Chroma
        self.ensure_regulations()

    # ============================================
    # 构建结构化输出链
    # ============================================
    def _build_chains(self, temperature: float | None = None):
        temp = self.temperature if temperature is None else temperature
        llm = ChatOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            model=self.model,
            temperature=temp,
        )
        extract_chain = self.extract_prompt | llm.with_structured_output(ClauseExtractionResult)
        risk_chain = self.risk_prompt | llm.with_structured_output(RiskReviewBatch)
        return extract_chain, risk_chain

    # ============================================
    # 法规依据库
    # ============================================
    def ensure_regulations(self) -> None:
        """Chroma 已有依据则复用，否则从 knowledge_base 目录向量化入库"""
        if self.regulation_store.count() == 0:
            self.reload_regulations()

    def reload_regulations(self) -> int:
        """重新读取 app/knowledge_base 目录并重建 regulations 集合"""
        self.kb.load_from_directory()
        self.regulation_store.clear()
        documents = self.kb.get_all()
        metadatas = self.kb.get_metadatas()
        if documents:
            self.regulation_store.add_documents(documents, metadatas=metadatas)
        print(f"📚 依据库已同步到 Chroma：{self.regulation_store.count()} 条")
        return len(documents)

    def regulations_status(self) -> dict:
        """依据库状态（条数/来源/分类/集合信息）"""
        self.ensure_regulations()
        metadatas = self.regulation_store.get_metadatas()
        law_counts = Counter(m.get("law_name", "未知来源") for m in metadatas)
        category_counts = Counter(m.get("category", "综合") for m in metadatas)
        total = self.regulation_store.count()
        return {
            "kb_dir": config.REGULATIONS_DIR,
            "document_count": total,
            "source_count": len(law_counts),
            "sources": dict(law_counts),
            "categories": dict(category_counts),
            "embedding_model": config.EMBEDDING_MODEL,
            "vector_store": {
                "backend": "chroma",
                "dir": self.regulation_store.persist_dir,
                "collection": self.regulation_store.collection_name,
                "count": total,
            },
            "retrieval_top_k": config.REG_RETRIEVAL_TOP_K,
            "similarity_threshold": config.REG_SIMILARITY_THRESHOLD,
        }

    def search_regulations(self, query: str, top_k: int | None = None) -> List[dict]:
        """检索法规/审查依据：过滤相似度阈值，最低保底返回最相关的 1 条"""
        self.ensure_regulations()
        top_k = max(1, int(top_k or config.REG_RETRIEVAL_TOP_K))
        results = self.regulation_store.search(query, top_k=top_k)
        filtered = [r for r in results if r["similarity"] >= config.REG_SIMILARITY_THRESHOLD]
        if not filtered and results:
            filtered = results[:1]

        output: List[dict] = []
        for item in filtered:
            md = item.get("metadata") or {}
            output.append(
                {
                    "text": item.get("text", ""),
                    "similarity": float(item.get("similarity", 0.0)),
                    "law_name": md.get("law_name", "依据库"),
                    "article": md.get("article", ""),
                    "title": md.get("title", "") or md.get("article", ""),
                    "category": md.get("category", "综合"),
                    "source": md.get("source", "依据库"),
                }
            )
        return output

    # ============================================
    # 第一步：条款抽取
    # ============================================
    def _extract_clauses(
        self,
        extract_chain,
        filename: str,
        raw_clauses: List[dict],
    ) -> Tuple[ClauseExtractionResult, str]:
        lines: List[str] = []
        for clause in raw_clauses:
            title = f" {clause['title']}" if clause.get("title") else ""
            lines.append(f"[{clause['clause_no']}]{title}\n{_truncate(clause['text'], 700)}")
        contract_text = "\n\n".join(lines)
        if len(contract_text) > 14000:
            contract_text = contract_text[:14000] + "\n……（内容过长已截断）"

        try:
            result = extract_chain.invoke(
                {"filename": filename, "contract_text": contract_text}
            )
            if result is None:
                return ClauseExtractionResult(), "条款抽取未返回结果，已按“其他”分类。"
            return result, ""
        except Exception as e:
            return ClauseExtractionResult(), f"条款抽取失败（{e}），已按“其他”分类。"

    # ============================================
    # 第二步：风险识别 + 引用依据映射
    # ============================================
    @staticmethod
    def _to_legal_basis(basis: dict) -> LegalBasis:
        return LegalBasis(
            law_name=basis.get("law_name", "依据库"),
            article=basis.get("article", ""),
            title=basis.get("title", ""),
            source=basis.get("source", "依据库"),
            excerpt=_truncate(basis.get("text", ""), 400),
            similarity=round(float(basis.get("similarity", 0.0)), 4),
        )

    def _review_batch(
        self,
        risk_chain,
        filename: str,
        batch: List[ClauseInfo],
        top_k: int | None = None,
    ) -> List[RiskItem]:
        sections: List[str] = []
        basis_by_idx: Dict[int, dict] = {}
        counter = 0
        clause_by_key: Dict[str, ClauseInfo] = {}

        for clause in batch:
            clause_by_key[_clause_key(clause.clause_no)] = clause
            query = f"{clause.clause_type} {clause.title}\n{clause.text[:600]}".strip()
            bases = self.search_regulations(query, top_k=top_k)
            # 同类别依据优先（不改变检索召回集合，只重排，便于大模型引用到正确类别的依据）
            if clause.clause_type and clause.clause_type != "其他":
                bases.sort(
                    key=lambda b: (
                        0 if b.get("category") == clause.clause_type else 1,
                        -float(b.get("similarity", 0.0)),
                    )
                )

            part = [
                f"[条款] 编号：{clause.clause_no} | 类别：{clause.clause_type} | 标题：{clause.title or '无'}",
                f"原文：{_truncate(clause.text, 1200)}",
            ]
            if bases:
                part.append("可参考依据（basis_refs 只能填以下编号，不得编造）：")
                for basis in bases:
                    counter += 1
                    basis_by_idx[counter] = basis
                    part.append(
                        f"[依据{counter}] 《{basis['law_name']}》{basis['article']}\n"
                        f"内容：{_truncate(basis['text'], 420)}\n"
                        f"相似度：{basis['similarity']:.3f}"
                    )
            else:
                part.append("可参考依据：无（没有合适依据时 basis_refs 返回空列表，不得编造法条）")
            sections.append("\n".join(part))

        prompt_sections = ("\n\n" + "-" * 40 + "\n\n").join(sections)
        result = risk_chain.invoke(
            {
                "clause_count": len(batch),
                "filename": filename,
                "clause_sections": prompt_sections,
            }
        )
        if result is None:
            return []

        risks: List[RiskItem] = []
        for draft in result.risks:
            clause = clause_by_key.get(_clause_key(draft.clause_no))
            if clause is None:
                # LLM 返回了不存在的条款编号，忽略该条以免张冠李戴
                continue

            legal_basis: List[LegalBasis] = []
            seen = set()
            for ref in draft.basis_refs or []:
                try:
                    idx = int(ref)
                except (TypeError, ValueError):
                    continue
                if idx in basis_by_idx and idx not in seen:
                    seen.add(idx)
                    legal_basis.append(self._to_legal_basis(basis_by_idx[idx]))

            risks.append(
                RiskItem(
                    risk_id="",
                    category=draft.category,
                    risk_level=draft.risk_level,
                    clause_no=clause.clause_no,
                    clause_text=_truncate(clause.text, 1500),
                    risk_description=draft.risk_description,
                    legal_basis=legal_basis,
                    legal_reasoning=draft.legal_reasoning,
                    suggestion=draft.suggestion,
                    revised_clause=draft.revised_clause,
                )
            )
        return risks

    def _build_missing_risk(self, category: str) -> RiskItem:
        """对缺失的必备条款生成中等风险提示与补充建议"""
        bases = self.search_regulations(f"{category} 合同条款 约定 审查", top_k=2)
        legal_basis = [self._to_legal_basis(b) for b in bases[:2]]
        reasoning = "；".join(
            f"《{b['law_name']}》{b['article']}对“{category}”相关事项作出规定"
            for b in bases[:2]
        )
        if reasoning:
            reasoning += "，建议在合同中补充对应约定。"
        return RiskItem(
            risk_id="",
            category=category,
            risk_level="中",
            clause_no="（缺失）",
            clause_text="",
            risk_description=MISSING_CLAUSE_DESCRIPTIONS.get(
                category, f"合同中未发现明确的【{category}】条款，发生争议时缺乏明确依据。"
            ),
            legal_basis=legal_basis,
            legal_reasoning=reasoning,
            suggestion=MISSING_CLAUSE_SUGGESTIONS.get(
                category, f"建议在合同中补充明确的【{category}】条款。"
            ),
            revised_clause="",
        )

    # ============================================
    # 主流程：审查一份已上传的合同
    # ============================================
    def review(
        self,
        contract_id: str,
        top_k: int | None = None,
        temperature: float | None = None,
    ) -> ReviewReport:
        started = time.time()
        rows = self.contract_store.get_by_where({"contract_id": contract_id})
        if not rows:
            raise ValueError("合同不存在或条款为空，请先上传合同")

        raw_clauses: List[dict] = []
        for row in rows:
            md = row.get("metadata") or {}
            raw_clauses.append(
                {
                    "clause_no": md.get("clause_no", ""),
                    "title": md.get("title", ""),
                    "text": row.get("text", ""),
                    "page": md.get("page") or None,
                }
            )
        filename = (rows[0].get("metadata") or {}).get("filename", "")

        warnings: List[str] = []
        if len(raw_clauses) > config.MAX_REVIEW_CLAUSES:
            warnings.append(
                f"合同共 {len(raw_clauses)} 条条款，本次仅审查前 {config.MAX_REVIEW_CLAUSES} 条。"
            )
            raw_clauses = raw_clauses[: config.MAX_REVIEW_CLAUSES]

        self.ensure_regulations()
        extract_chain, risk_chain = self._build_chains(temperature)

        # 1) 条款抽取（结构化输出：分类/标题/摘要/初筛）
        extracted, extraction_warning = self._extract_clauses(extract_chain, filename, raw_clauses)
        if extraction_warning:
            warnings.append(extraction_warning)

        extracted_by_key = {}
        for item in extracted.clauses or []:
            extracted_by_key[_clause_key(item.clause_no)] = item

        clauses: List[ClauseInfo] = []
        for raw in raw_clauses:
            item = extracted_by_key.get(_clause_key(raw["clause_no"]))
            clauses.append(
                ClauseInfo(
                    clause_no=raw["clause_no"],
                    clause_type=item.clause_type if item else "其他",
                    title=(item.title if item and item.title else raw["title"]) or "",
                    text=raw["text"],
                    page=raw["page"],
                    summary=item.summary if item else "",
                    risk_hint=bool(item.risk_hint) if item else False,
                )
            )

        # 2) 分批风险识别（检索依据 + 结构化输出）
        risks: List[RiskItem] = []
        for start in range(0, len(clauses), self.BATCH_SIZE):
            batch = clauses[start : start + self.BATCH_SIZE]
            batch_no = start // self.BATCH_SIZE + 1
            try:
                risks.extend(self._review_batch(risk_chain, filename, batch, top_k=top_k))
            except Exception as e:
                warnings.append(f"第 {batch_no} 批条款风险审查失败：{e}")

        # 3) 缺失必备条款检查
        found_categories = {c.clause_type for c in clauses}
        missing = [cat for cat in RISK_CATEGORIES if cat not in found_categories]
        for category in missing:
            risks.append(self._build_missing_risk(category))

        # 4) 排序 + 重新编号（高→中→低，同级别按条款顺序）
        clause_order = {c.clause_no: i for i, c in enumerate(clauses)}
        risks.sort(
            key=lambda r: (
                self.LEVEL_ORDER.get(r.risk_level, 3),
                clause_order.get(r.clause_no, 10_000),
            )
        )
        for idx, risk in enumerate(risks, 1):
            risk.risk_id = f"R{idx}"

        counts = Counter(r.risk_level for r in risks)
        risk_counts = {"高": counts.get("高", 0), "中": counts.get("中", 0), "低": counts.get("低", 0)}
        overall = "高" if risk_counts["高"] else ("中" if risk_counts["中"] else "低")

        report = ReviewReport(
            review_id=uuid.uuid4().hex[:12],
            contract_id=contract_id,
            filename=filename,
            contract_type=extracted.contract_type if extracted else "",
            parties=list(extracted.parties) if extracted else [],
            summary=extracted.summary if extracted else "",
            overall_risk_level=overall,
            risk_counts=risk_counts,
            clauses=clauses,
            risks=risks,
            missing_clauses=missing,
            warnings=warnings,
            model=self.model,
            knowledge_count=self.regulation_store.count(),
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._save_report(report)
        print(
            f"✅ 合同审查完成：{filename}（条款 {len(clauses)} 条，风险 {len(risks)} 个，"
            f"整体等级 {overall}，耗时 {time.time() - started:.1f}s）"
        )
        return report

    # ============================================
    # 报告持久化
    # ============================================
    def _report_path(self, contract_id: str) -> Path:
        return self.reports_dir / f"{contract_id}.json"

    def _save_report(self, report: ReviewReport) -> None:
        self._report_path(report.contract_id).write_text(
            json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get_report(self, contract_id: str) -> Optional[dict]:
        """读取某合同最近一次的审查报告"""
        path = self._report_path(contract_id)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def list_reports(self, contract_ids: Optional[set] = None) -> List[dict]:
        """已生成的审查报告摘要列表（按时间倒序）；传入 contract_ids 时仅返回这些合同的报告"""
        items: List[dict] = []
        for path in sorted(self.reports_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if contract_ids is not None and data.get("contract_id") not in contract_ids:
                continue
            items.append(
                {
                    "review_id": data.get("review_id"),
                    "contract_id": data.get("contract_id"),
                    "filename": data.get("filename"),
                    "overall_risk_level": data.get("overall_risk_level"),
                    "risk_counts": data.get("risk_counts"),
                    "created_at": data.get("created_at"),
                }
            )
        return items
