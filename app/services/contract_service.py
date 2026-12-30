# app/services/contract_service.py
"""合同管理服务：上传解析、条款入库（Chroma contracts 集合）、列表、条款查看、删除"""
import json
import re
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from app.config import config
from app.rag.contract_parser import parse_contract
from app.rag.vector_store import VectorStore

_INDEX_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _safe_filename(filename: str) -> str:
    """去掉路径与非法字符，避免文件保存越界"""
    name = Path(filename or "contract").name
    name = re.sub(r'[\\/:*?"<>|]+', "_", name).strip() or "contract"
    return name[:80]


class ContractService:
    """合同上传与条款管理"""

    def __init__(self):
        self.store = VectorStore(config.CONTRACTS_COLLECTION)
        self.index_file = Path(config.CONTRACTS_INDEX_FILE)
        self.uploads_dir = Path(config.UPLOADS_DIR)
        self.reports_dir = Path(config.REPORTS_DIR)
        self.index_file.parent.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    # ============================================
    # 合同索引（本地 JSON）
    # ============================================
    def _load_index(self) -> Dict[str, dict]:
        if not self.index_file.exists():
            return {}
        try:
            data = json.loads(self.index_file.read_text(encoding="utf-8"))
            contracts = data.get("contracts", {}) if isinstance(data, dict) else {}
            return contracts if isinstance(contracts, dict) else {}
        except Exception:
            return {}

    def _save_index(self, contracts: Dict[str, dict]) -> None:
        self.index_file.write_text(
            json.dumps({"contracts": contracts}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ============================================
    # 上传并解析入库
    # ============================================
    def upload_contract(self, filename: str, content: bytes, owner: Optional[str] = None) -> dict:
        """上传合同：解析 → 按条款切分 → 写入 Chroma contracts 集合（owner 为所属用户 ID）"""
        max_bytes = config.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if len(content) > max_bytes:
            raise ValueError(f"文件大小超过限制（最大 {config.MAX_UPLOAD_SIZE_MB} MB）")

        parsed = parse_contract(filename, content)
        contract_id = uuid.uuid4().hex[:12]
        uploaded_at = _now()

        documents: List[str] = []
        metadatas: List[Dict] = []
        ids: List[str] = []
        for i, clause in enumerate(parsed.clauses):
            documents.append(clause.text)
            metadatas.append(
                {
                    "contract_id": contract_id,
                    "filename": parsed.filename,
                    "clause_no": clause.clause_no,
                    "title": clause.title or "",
                    "page": int(clause.page or 0),
                    "chunk_index": i,
                    "type": "contract",
                    "upload_time": uploaded_at,
                    "owner": owner or "",
                }
            )
            ids.append(f"{contract_id}_{i}")

        added = self.store.add_documents(documents, metadatas=metadatas, ids=ids)

        # 保存原始文件留档
        stored_name = f"{contract_id}_{_safe_filename(parsed.filename)}"
        (self.uploads_dir / stored_name).write_bytes(content)

        info = {
            "contract_id": contract_id,
            "filename": parsed.filename,
            "file_type": parsed.file_type,
            "size_bytes": len(content),
            "text_chars": len(parsed.text),
            "clause_count": added,
            "uploaded_at": uploaded_at,
            "stored_file": stored_name,
            "last_review_time": "",
            "overall_risk_level": "",
            "risk_count": 0,
            "owner": owner or "",
        }
        with _INDEX_LOCK:
            index = self._load_index()
            index[contract_id] = info
            self._save_index(index)
        return info

    # ============================================
    # 查询
    # ============================================
    def _with_report_flag(self, info: dict) -> dict:
        data = dict(info)
        data["has_report"] = (self.reports_dir / f"{info['contract_id']}.json").exists()
        return data

    def list_contracts(self, owner: Optional[str] = None) -> List[dict]:
        """合同列表（按上传时间倒序）；传入 owner 时仅返回该账号的合同"""
        with _INDEX_LOCK:
            index = self._load_index()
        items = []
        for info in index.values():
            if owner is not None and info.get("owner") != owner:
                continue
            items.append(self._with_report_flag(info))
        items.sort(key=lambda x: x.get("uploaded_at", ""), reverse=True)
        return items

    def get_contract(self, contract_id: str, owner: Optional[str] = None) -> Optional[dict]:
        """获取单个合同；传入 owner 时校验归属，不属于该账号则返回 None"""
        with _INDEX_LOCK:
            index = self._load_index()
        info = index.get(contract_id)
        if not info:
            return None
        if owner is not None and info.get("owner") != owner:
            return None
        return self._with_report_flag(info)

    def get_clauses(self, contract_id: str, owner: Optional[str] = None) -> List[dict]:
        """获取合同切分后的条款（按 chunk_index 排序）；传入 owner 时校验归属"""
        if owner is not None and self.get_contract(contract_id, owner=owner) is None:
            return []
        rows = self.store.get_by_where({"contract_id": contract_id})
        clauses: List[dict] = []
        for row in rows:
            md = row.get("metadata") or {}
            clauses.append(
                {
                    "clause_no": md.get("clause_no", ""),
                    "title": md.get("title", ""),
                    "page": md.get("page") or None,
                    "chunk_index": md.get("chunk_index", 0),
                    "text": row.get("text", ""),
                    "clause_type": md.get("clause_type", ""),
                }
            )
        return clauses

    # ============================================
    # 审查结果回写
    # ============================================
    def update_review_summary(
        self,
        contract_id: str,
        overall_risk_level: str,
        risk_count: int,
        review_time: str,
        owner: Optional[str] = None,
    ) -> None:
        """审查完成后更新合同索引里的最近审查信息"""
        with _INDEX_LOCK:
            index = self._load_index()
            if contract_id in index:
                if owner is not None and index[contract_id].get("owner") != owner:
                    return
                index[contract_id]["last_review_time"] = review_time
                index[contract_id]["overall_risk_level"] = overall_risk_level
                index[contract_id]["risk_count"] = risk_count
                self._save_index(index)

    # ============================================
    # 删除
    # ============================================
    def delete_contract(self, contract_id: str, owner: Optional[str] = None) -> dict:
        """删除合同：Chroma 条款 + 审查报告 + 原始文件 + 索引；传入 owner 时校验归属"""
        with _INDEX_LOCK:
            index = self._load_index()
            info = index.get(contract_id)
        if owner is not None and (info is None or info.get("owner") != owner):
            raise ValueError("合同不存在")
        deleted_vectors = self.store.delete_by_where({"contract_id": contract_id})
        if info is None and deleted_vectors == 0:
            raise ValueError("合同不存在")

        # 删除审查报告
        report_path = self.reports_dir / f"{contract_id}.json"
        report_existed = report_path.exists()
        if report_existed:
            report_path.unlink()

        # 删除原始上传文件
        stored_file = (info or {}).get("stored_file")
        if stored_file:
            upload_path = self.uploads_dir / stored_file
            if upload_path.exists():
                upload_path.unlink()

        with _INDEX_LOCK:
            index = self._load_index()
            index.pop(contract_id, None)
            self._save_index(index)

        return {
            "contract_id": contract_id,
            "deleted_vectors": deleted_vectors,
            "deleted_report": report_existed,
        }

    # ============================================
    # 旧数据迁移：把无归属的历史合同交给首个注册账号
    # ============================================
    def migrate_legacy_owner(self, owner: str) -> List[str]:
        """将索引中尚未设置 owner 的旧合同及 Chroma 元数据归属到指定账号"""
        if not owner:
            return []
        migrated: List[str] = []
        with _INDEX_LOCK:
            index = self._load_index()
            for contract_id, info in index.items():
                if not info.get("owner"):
                    info["owner"] = owner
                    migrated.append(contract_id)
            if migrated:
                self._save_index(index)
        for contract_id in migrated:
            try:
                self.store.update_metadata({"contract_id": contract_id}, {"owner": owner})
            except Exception as e:  # pragma: no cover
                print(f"⚠️ 更新旧合同向量归属失败 {contract_id}: {e}")
        return migrated
