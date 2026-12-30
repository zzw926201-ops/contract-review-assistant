# app/agent/tools.py
"""合同审查 Agent 工具：复用 ContractService / ReviewService 的现有能力

支持按账号隔离：build_agent_tools(..., owner_id=用户ID) 生成只操作该账号数据的工具集。
"""
import ast
import operator
from typing import Any, List, Optional

from langchain_core.tools import tool

from app.config import config

_contract_service = None
_review_service = None


def init_services(contract_service=None, review_service=None):
    """注入业务服务实例（兼容旧用法：模块级工具使用全局服务）"""
    global _contract_service, _review_service
    if contract_service is not None:
        _contract_service = contract_service
    if review_service is not None:
        _review_service = review_service


def _truncate(text: str, limit: int = 300) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "……"


def build_agent_tools(
    contract_service=None,
    review_service=None,
    owner_id: Optional[str] = None,
    use_global: bool = False,
):
    """构建绑定到指定账号（owner_id）的 Agent 工具集

    - owner_id 不为 None 时，合同/条款/报告/审查工具只能访问该账号的数据。
    - use_global=True 时从模块级全局服务读取（兼容旧用法）。
    """

    def _cs():
        return _contract_service if use_global else contract_service

    def _rs():
        return _review_service if use_global else review_service

    @tool
    def list_contracts() -> str:
        """列出当前账号已上传的全部合同（合同ID、文件名、条款数、是否已生成审查报告及最近审查结果）。当用户询问有哪些合同、或未指明要操作哪份合同时先调用。"""
        cs = _cs()
        if cs is None:
            return "合同服务未初始化。"
        try:
            items = cs.list_contracts(owner=owner_id)
        except Exception as e:
            return f"查询合同列表失败：{e}"
        if not items:
            return "暂无已上传合同。请先在前端上传合同（支持 PDF/DOCX/TXT/MD）。"
        lines = [f"共 {len(items)} 份合同："]
        for c in items:
            bits = [
                f"合同ID：{c.get('contract_id', '')}",
                f"文件名：{c.get('filename', '')}",
                f"条款数：{c.get('clause_count', 0)}",
            ]
            if c.get("overall_risk_level"):
                bits.append(
                    f"最近审查：{c.get('overall_risk_level')}风险 / "
                    f"{c.get('risk_count', 0)} 个风险点（{c.get('last_review_time', '')}）"
                )
            bits.append("已生成审查报告" if c.get("has_report") else "尚未生成审查报告")
            lines.append("- " + "；".join(bits))
        return "\n".join(lines)

    @tool
    def get_contract_clauses(contract_id: str) -> str:
        """查看指定合同的基本信息与全部条款原文（按条款号/标题/正文）。当用户询问合同条款内容、具体约定或需要分析某条款时使用。

        Args:
            contract_id: 合同ID（可由 list_contracts 获取，例如 7734c6560627）
        """
        cs = _cs()
        if cs is None:
            return "合同服务未初始化。"
        contract_id = (contract_id or "").strip()
        try:
            info = cs.get_contract(contract_id, owner=owner_id)
            clauses = cs.get_clauses(contract_id, owner=owner_id)
        except Exception as e:
            return f"查询合同条款失败：{e}"
        if info is None:
            return f"未找到合同 {contract_id}，请先调用 list_contracts 确认合同ID。"
        lines = []
        lines.append(
            f"合同文件：{info.get('filename', '')}（合同ID：{contract_id}，"
            f"条款数：{info.get('clause_count', len(clauses))}，上传时间：{info.get('uploaded_at', '')}）"
        )
        if not clauses:
            lines.append("该合同暂无条款。")
            return "\n".join(lines)
        for c in clauses:
            title = f"《{c.get('title')}》" if c.get("title") else ""
            page = f"（第{c.get('page')}页）" if c.get("page") else ""
            lines.append(f"[{c.get('clause_no', '')}]{title}{page} {_truncate(c.get('text', ''), 400)}")
        return "\n".join(lines)

    @tool
    def search_regulations(query: str, top_k: int = 3) -> str:
        """检索内置法规/企业审查依据库（Chroma regulations 集合，全局共享），返回法规名、条号、来源、相似度与条文摘录。当需要为合同条款或风险点寻找法律/审查依据时使用。

        Args:
            query: 检索内容，例如“违约金过高 调整”“单方解除权”“保密义务”
            top_k: 返回条数，1~10，默认 3
        """
        rs = _rs()
        if rs is None:
            return "审查服务未初始化。"
        try:
            top_k = max(1, min(10, int(top_k or 3)))
            results = rs.search_regulations(query, top_k=top_k)
        except Exception as e:
            return f"检索依据库失败：{e}"
        if not results:
            return "依据库未检索到相关内容。"
        lines = []
        for i, r in enumerate(results, 1):
            lines.append(
                f"[{i}]《{r.get('law_name', '')}》{r.get('article', '')} {r.get('title', '')}"
                f"（来源：{r.get('source', '')}，相似度 {float(r.get('similarity', 0)):.3f}，"
                f"类别：{r.get('category', '')}）\n    {_truncate(r.get('text', ''), 300)}"
            )
        return "\n".join(lines)

    @tool
    def get_review_report(contract_id: str, risk_level: str = "") -> str:
        """读取指定合同已生成的审查报告（整体风险等级、高/中/低风险数量、缺失条款、风险点及引用依据/修改建议）。当用户询问审查结果、有哪些风险点、某等级的风险时使用。

        Args:
            contract_id: 合同ID
            risk_level: 可选风险等级筛选：“高”“中”“低”；留空或“全部”表示全部等级
        """
        rs = _rs()
        cs = _cs()
        if rs is None:
            return "审查服务未初始化。"
        contract_id = (contract_id or "").strip()
        if owner_id is not None:
            try:
                info = cs.get_contract(contract_id, owner=owner_id) if cs is not None else None
            except Exception as e:
                return f"查询合同失败：{e}"
            if info is None:
                return f"未找到合同 {contract_id}，请先调用 list_contracts 确认合同ID。"
        try:
            report = rs.get_report(contract_id)
        except Exception as e:
            return f"读取审查报告失败：{e}"
        if not report:
            return (
                f"合同 {contract_id} 尚未生成审查报告。"
                "如用户明确要求审查合同，可调用 review_contract。"
            )
        counts = report.get("risk_counts") or {}
        lines = [
            f"合同：{report.get('filename', '')}（ID：{contract_id}，审查时间：{report.get('created_at', '')}）",
            f"整体风险等级：{report.get('overall_risk_level', '')}；"
            f"风险统计：高 {counts.get('高', 0)} / 中 {counts.get('中', 0)} / 低 {counts.get('低', 0)}",
        ]
        if report.get("contract_type"):
            lines.append(f"合同类型：{report['contract_type']}")
        if report.get("parties"):
            lines.append(f"合同当事人：{'、'.join(report['parties'])}")
        if report.get("summary"):
            lines.append(f"合同概述：{report['summary']}")
        missing = report.get("missing_clauses") or []
        lines.append("缺失关键条款：" + ("、".join(missing) if missing else "无"))

        level = (risk_level or "").strip()
        risks = report.get("risks") or []
        if level in ("高", "中", "低"):
            risks = [r for r in risks if r.get("risk_level") == level]
            lines.append(f"筛选风险等级：{level}（共 {len(risks)} 个）")
        lines.append(f"风险点列表（共 {len(risks)} 个）：")
        for r in risks[:15]:
            bases = r.get("legal_basis") or []
            basis_text = "；".join(
                f"《{b.get('law_name', '')}》{b.get('article', '')}" for b in bases
            ) or "未匹配到明确依据"
            lines.append(
                f"- {r.get('risk_id', '')} [{r.get('risk_level', '')}风险] "
                f"{r.get('category', '')} · {r.get('clause_no', '')}\n"
                f"  风险说明：{_truncate(r.get('risk_description', ''), 220)}\n"
                f"  引用依据：{basis_text}\n"
                f"  修改建议：{_truncate(r.get('suggestion', ''), 220)}"
            )
        if len(risks) > 15:
            lines.append(f"……其余 {len(risks) - 15} 个风险点请提示用户在前端报告页签查看。")
        return "\n".join(lines)

    @tool
    def review_contract(contract_id: str, top_k: int = 3, temperature: float = 0.2) -> str:
        """对指定合同执行完整智能审查（条款抽取 → 法规依据检索 → 风险点识别 → 修改建议 → 生成报告，耗时约 30~180 秒）。仅当用户明确要求“审查合同/全面检查风险/生成审查报告”时调用。

        Args:
            contract_id: 合同ID（先用 list_contracts 确认）
            top_k: 每条条款检索依据条数，1~6，默认 3
            temperature: 温度参数，0~1，默认 0.2
        """
        rs = _rs()
        cs = _cs()
        if rs is None:
            return "审查服务未初始化。"
        if cs is None:
            return "合同服务未初始化。"
        contract_id = (contract_id or "").strip()
        try:
            info = cs.get_contract(contract_id, owner=owner_id)
        except Exception as e:
            return f"查询合同失败：{e}"
        if info is None:
            return f"未找到合同 {contract_id}，请先调用 list_contracts 确认合同ID。"

        try:
            top_k = max(1, min(6, int(top_k or 3)))
            temperature = max(0.0, min(1.0, float(temperature)))
        except (TypeError, ValueError):
            top_k = 3
            temperature = config.DEFAULT_TEMPERATURE

        try:
            report = rs.review(
                contract_id=contract_id,
                top_k=top_k,
                temperature=temperature,
            )
        except ValueError as e:
            return f"审查失败：{e}"
        except Exception as e:
            return f"审查过程异常：{e}"

        # 与 /api/review 保持一致：回写合同索引中的最近审查信息
        try:
            cs.update_review_summary(
                contract_id=report.contract_id,
                overall_risk_level=report.overall_risk_level,
                risk_count=len(report.risks),
                review_time=report.created_at,
                owner=owner_id,
            )
        except Exception:
            pass

        counts = report.risk_counts or {}
        lines = [
            f"审查完成：{report.filename}（合同ID：{contract_id}，审查时间：{report.created_at}）",
            f"合同类型：{report.contract_type or '未识别'}；当事人：{'、'.join(report.parties) or '未识别'}",
            f"整体风险等级：{report.overall_risk_level}；"
            f"风险统计：高 {counts.get('高', 0)} / 中 {counts.get('中', 0)} / 低 {counts.get('低', 0)}"
            f"（共 {len(report.risks)} 个风险点）",
            "缺失关键条款：" + ("、".join(report.missing_clauses) if report.missing_clauses else "无"),
            "主要风险点：",
        ]
        for r in report.risks[:10]:
            lines.append(
                f"- {r.risk_id} [{r.risk_level}风险] {r.category} · {r.clause_no}："
                f"{_truncate(r.risk_description, 160)}"
            )
        if len(report.risks) > 10:
            lines.append(f"……其余 {len(report.risks) - 10} 个风险点已保存到审查报告，可在前端页签查看。")
        return "\n".join(lines)

    @tool
    def calculate(expression: str) -> str:
        """计算数学表达式，支持加减乘除、乘方、取余和括号。当用户需要违约金、折扣、比例、金额核算等计算时使用。

        Args:
            expression: 数学表达式，例如 "100000*0.0005*30"、"9999*0.9"
        """
        expression = (expression or "").strip()
        if not expression:
            return "计算失败：表达式为空。"
        if len(expression) > 200:
            return "计算失败：表达式过长。"
        try:
            tree = ast.parse(expression, mode="eval")
            result = _eval_node(tree)
        except Exception as e:
            return f"计算失败：{e}"
        if isinstance(result, float):
            result = round(result, 6)
            if result == int(result) and abs(result) < 1e15:
                result = int(result)
        return f"{expression} = {result}"

    return [
        list_contracts,
        get_contract_clauses,
        search_regulations,
        get_review_report,
        review_contract,
        calculate,
    ]


_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_ALLOWED_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_node(node: ast.AST) -> Any:
    """只允许数字字面量、括号与四则/乘方/取余运算的安全求值"""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        raise ValueError("仅支持数字常量")
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > 100 or abs(left) > 1e6:
                raise ValueError("指数或底数过大")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("除数不能为 0")
        return _ALLOWED_BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARYOPS:
        return _ALLOWED_UNARYOPS[type(node.op)](_eval_node(node.operand))
    raise ValueError("仅支持数字、括号和 + - * / // % ** 运算")


# 兼容旧导入：模块级全局工具（不绑定账号，CLI/测试用）
AGENT_TOOLS = build_agent_tools(use_global=True)
