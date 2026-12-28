"""测试2：Chroma 依据库向量化与检索（不调用大模型）

把 app/knowledge_base 下的法规/审查规则写入 Chroma 的 regulations 集合，
并测试几条典型风险条款能否检索到对应依据。

运行：python test_2_chroma.py
"""
from app.config import config
from app.rag.knowledge_base import RegulationKnowledgeBase
from app.rag.vector_store import VectorStore

kb = RegulationKnowledgeBase()
loaded = kb.load_from_directory()
print(f"\n依据库文件加载条目：{loaded}")
assert loaded > 0, "依据库为空，请检查 app/knowledge_base 目录"

vs = VectorStore(config.REGULATIONS_COLLECTION)
vs.clear()
added = vs.add_documents(kb.get_all(), metadatas=kb.get_metadatas())
print(f"写入 Chroma 集合 {vs.collection_name}：{added} 条，当前 count={vs.count()}")
assert vs.count() == loaded

queries = [
    "乙方逾期交付，每逾期一日按合同总价款的 5% 支付违约金",
    "甲方有权随时单方面解除合同且不承担任何责任",
    "验收合格后尽快支付剩余款项，甲方逾期付款无需承担责任",
    "既约定向甲方所在地法院起诉，又约定提交仲裁委员会仲裁",
    "乙方因故意造成甲方财产损失不承担赔偿责任",
    "货物毁损灭失风险自交付承运人时由甲方承担",
    "合同未约定保密条款与知识产权归属",
]
for query in queries:
    print(f"\nQ：{query}")
    results = vs.search(query, top_k=3)
    for item in results:
        md = item["metadata"]
        print(
            f"  - [{item['similarity']:.3f}] 《{md.get('law_name')}》{md.get('article')}"
            f"（分类：{md.get('category')}，来源：{md.get('source')}）"
        )

print("\n✅ Chroma 依据库测试通过")
