"""测试4：端到端合同审查（需要调用 DeepSeek，耗时约 1~3 分钟）

流程：上传示例合同 → 条款抽取（结构化输出）→ 检索引用依据（Chroma）→ 风险识别 → 修改建议 → 报告落盘

运行：python test_4_e2e.py
"""
from pathlib import Path

from app.config import config
from app.services.contract_service import ContractService
from app.services.review_service import ReviewService

ROOT = Path(__file__).resolve().parent
sample = ROOT / "samples" / "采购合同_示例.txt"

assert config.validate(), "请在 .env 中配置 DEEPSEEK_API_KEY"

contract_service = ContractService()
info = contract_service.upload_contract(sample.name, sample.read_bytes())
print(f"\n📤 已上传合同：{info['contract_id']}（{info['clause_count']} 条条款）")

review_service = ReviewService(
    api_key=config.DEEPSEEK_API_KEY,
    base_url=config.BASE_URL,
    model=config.DEEPSEEK_MODEL,
)
print(f"📚 依据库：{review_service.regulation_store.count()} 条")

report = review_service.review(info["contract_id"])
contract_service.update_review_summary(
    contract_id=report.contract_id,
    overall_risk_level=report.overall_risk_level,
    risk_count=len(report.risks),
    review_time=report.created_at,
)

print("\n========== 审查结果概览 ==========")
print("合同类型：", report.contract_type)
print("合同当事人：", report.parties)
print("合同概述：", report.summary)
print("整体风险等级：", report.overall_risk_level, "｜ 风险统计：", report.risk_counts)
print("缺失条款：", report.missing_clauses or "无")
print("审查提示：", report.warnings or "无")

print("\n========== 条款抽取 ==========")
for c in report.clauses:
    flag = "⚠️" if c.risk_hint else "  "
    print(f"{flag} {c.clause_no} [{c.clause_type}] {c.title} - {c.summary}")

print("\n========== 风险点 / 引用依据 / 修改建议 ==========")
for r in report.risks:
    print(f"\n[{r.risk_id}] {r.risk_level}风险 | {r.category} | {r.clause_no}")
    print("  风险说明：", r.risk_description)
    if r.legal_basis:
        for b in r.legal_basis:
            print(f"  引用依据： 《{b.law_name}》{b.article}（来源：{b.source}，相似度 {b.similarity:.3f}）")
    else:
        print("  引用依据： 未匹配到明确依据")
    print("  依据分析：", r.legal_reasoning)
    print("  修改建议：", r.suggestion)
    if r.revised_clause:
        print("  建议条款：", r.revised_clause)

print("\n报告文件：", review_service._report_path(report.contract_id))
print(f"\n✅ 端到端审查测试通过（contract_id={report.contract_id}，可在前端选择该合同查看报告）")
