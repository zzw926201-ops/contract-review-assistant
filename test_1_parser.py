"""测试1：合同解析与条款切分（不调用大模型、不依赖向量库）

运行：python test_1_parser.py
"""
from pathlib import Path

from app.rag.contract_parser import parse_contract

ROOT = Path(__file__).resolve().parent
sample = ROOT / "samples" / "采购合同_示例.txt"

parsed = parse_contract(sample.name, sample.read_bytes())
print(f"文件：{parsed.filename}（{parsed.file_type}），全文 {len(parsed.text)} 字")
print(f"切分条款数：{len(parsed.clauses)}")
for clause in parsed.clauses:
    preview = clause.text.replace("\n", " ")[:50]
    print(f"- {clause.clause_no} | 标题={clause.title!r} | 页码={clause.page} | {preview}...")

assert len(parsed.clauses) >= 8, "应至少切分出 8 条条款"
assert parsed.clauses[0].clause_no == "合同首部"
assert any(c.clause_no == "第九条" for c in parsed.clauses)
print("\n✅ 解析器测试通过")
