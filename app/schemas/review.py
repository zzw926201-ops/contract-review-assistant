# app/schemas/review.py
"""合同审查相关的 Pydantic 结构化输出模型"""
from typing import Literal

from pydantic import BaseModel, Field

# 8 类常见合同风险（同时用于条款分类与缺失条款检查）
RISK_CATEGORIES = [
    "主体资格",
    "标的与价款",
    "付款条款",
    "交付与验收",
    "违约责任",
    "解除与终止",
    "保密与知识产权",
    "争议解决",
]

RiskCategory = Literal[
    "主体资格",
    "标的与价款",
    "付款条款",
    "交付与验收",
    "违约责任",
    "解除与终止",
    "保密与知识产权",
    "争议解决",
    "其他",
]

ClauseCategory = Literal[
    "主体资格",
    "标的与价款",
    "付款条款",
    "交付与验收",
    "违约责任",
    "解除与终止",
    "保密与知识产权",
    "争议解决",
    "其他",
]

RiskLevel = Literal["高", "中", "低"]


# ============================================
# 第一步：条款抽取（LLM 只做分类/概括，原文由后端保留）
# ============================================
class ExtractedClause(BaseModel):
    """LLM 抽取出的单条条款信息"""

    clause_no: str = Field(..., description="条款编号，必须与输入中的编号完全一致")
    clause_type: ClauseCategory = Field(..., description="条款类别（8 类之一，无法归类填“其他”）")
    title: str = Field("", description="条款标题或主题，可为空")
    summary: str = Field("", description="一句话概括该条款内容")
    risk_hint: bool = Field(False, description="初筛是否可能存在风险")


class ClauseExtractionResult(BaseModel):
    """整份合同的条款抽取结果"""

    contract_type: str = Field("", description="合同类型，如采购合同、技术服务合同、租赁合同")
    parties: list[str] = Field(default_factory=list, description="合同当事人名称列表")
    summary: str = Field("", description="合同一句话概述")
    clauses: list[ExtractedClause] = Field(default_factory=list, description="条款列表")


# ============================================
# 第二步：风险识别（LLM 输出结构化风险项，依据由后端按编号映射）
# ============================================
class RiskDraft(BaseModel):
    """LLM 输出的风险项草稿（basis_refs 引用检索到的依据编号）"""

    clause_no: str = Field(..., description="对应条款编号，必须与输入中的编号一致")
    category: RiskCategory = Field(..., description="风险类别：8 类之一或“其他”")
    risk_level: RiskLevel = Field(..., description="风险等级：高/中/低")
    risk_description: str = Field(..., description="风险说明：为什么有风险、可能导致什么后果")
    basis_refs: list[int] = Field(
        default_factory=list,
        description="引用的依据编号列表（只能引用提示中给出的编号，不得编造）",
    )
    legal_reasoning: str = Field("", description="依据与风险点的对应分析")
    suggestion: str = Field(..., description="可执行的修改建议")
    revised_clause: str = Field("", description="建议修改后的条款文本（可直接替换原条款）")


class RiskReviewBatch(BaseModel):
    """一批条款的风险审查结果"""

    risks: list[RiskDraft] = Field(default_factory=list, description="存在风险的条款列表；无风险返回空列表")


# ============================================
# 最终报告模型
# ============================================
class ClauseInfo(BaseModel):
    """切分后的合同条款（含分类）"""

    clause_no: str
    clause_type: str = "其他"
    title: str = ""
    text: str
    page: int | None = None
    summary: str = ""
    risk_hint: bool = False


class LegalBasis(BaseModel):
    """引用依据（来自 Chroma 检索到的法规/审查规则）"""

    law_name: str = Field(..., description="法规/依据名称")
    article: str = Field("", description="条文/章节号")
    title: str = Field("", description="条文标题/主题")
    source: str = Field(..., description="依据来源文件名")
    excerpt: str = Field("", description="条文原文片段")
    similarity: float = 0.0


class RiskItem(BaseModel):
    """风险点（含引用依据与修改建议）"""

    risk_id: str
    category: str
    risk_level: RiskLevel
    clause_no: str
    clause_text: str = ""
    risk_description: str
    legal_basis: list[LegalBasis] = Field(default_factory=list)
    legal_reasoning: str = ""
    suggestion: str
    revised_clause: str = ""


class ReviewReport(BaseModel):
    """合同审查报告"""

    review_id: str
    contract_id: str
    filename: str
    contract_type: str = ""
    parties: list[str] = Field(default_factory=list)
    summary: str = ""
    overall_risk_level: RiskLevel = "低"
    risk_counts: dict[str, int] = Field(default_factory=dict)
    clauses: list[ClauseInfo] = Field(default_factory=list)
    risks: list[RiskItem] = Field(default_factory=list)
    missing_clauses: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    model: str = ""
    knowledge_count: int = 0
    created_at: str = ""
