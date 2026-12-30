# app/rag/vector_store.py
"""Chroma 向量数据库封装（BGE-small 版，参考 day06 文档 + day5 实现）

- PersistentClient 持久化到 CHROMA_DB_DIR
- 绑定 BGE 向量函数（config.EMBEDDING_MODEL）
- 集合使用 cosine 距离
- add / search / get_by_where / delete_by_where / clear / count
"""
from typing import Dict, List, Optional

import chromadb

from app.config import config
from app.rag.embeddings import create_embedding_function

# 同一持久化目录复用同一个 Chroma 客户端，避免重复创建
_CLIENTS: Dict[str, "chromadb.api.ClientAPI"] = {}


def _get_client(persist_dir: str):
    if persist_dir not in _CLIENTS:
        _CLIENTS[persist_dir] = chromadb.PersistentClient(path=persist_dir)
    return _CLIENTS[persist_dir]


class VectorStore:
    """Chroma 向量数据库（使用 BGE-small 模型）"""

    def __init__(
        self,
        collection_name: Optional[str] = None,
        persist_dir: Optional[str] = None,
        embedding_model: Optional[str] = None,
    ):
        self.collection_name = collection_name or config.REGULATIONS_COLLECTION
        self.persist_dir = persist_dir or config.CHROMA_DB_DIR
        self.embedding_model = embedding_model or config.EMBEDDING_MODEL

        # 1. 持久化客户端（重启后数据不丢）
        self.client = _get_client(self.persist_dir)

        # 2. 创建/复用 BGE 向量函数
        self.bge_embedding = create_embedding_function()

        # 3. 获取或创建集合（cosine 距离，similarity = 1 - distance）
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.bge_embedding,
            metadata={"hnsw:space": "cosine"},
        )
        print(f"✅ Chroma集合就绪：{self.collection_name}（{self.collection.count()} 条）")

    # ============================================
    # 写入
    # ============================================
    def add_documents(
        self,
        documents: List[str],
        metadatas: Optional[List[Dict]] = None,
        ids: Optional[List[str]] = None,
    ) -> int:
        """添加文档到向量库（Chroma 自动向量化）"""
        if not documents:
            return 0
        if metadatas is not None and len(metadatas) != len(documents):
            raise ValueError("metadatas 长度必须与 documents 一致")

        if ids is None:
            existing_ids = set(self.collection.get()["ids"])
            next_idx = len(existing_ids)
            ids = []
            for _ in range(len(documents)):
                while f"doc_{next_idx}" in existing_ids:
                    next_idx += 1
                ids.append(f"doc_{next_idx}")
                existing_ids.add(f"doc_{next_idx}")
                next_idx += 1
        elif len(ids) != len(documents):
            raise ValueError("ids 长度必须与 documents 一致")

        self.collection.add(documents=documents, ids=ids, metadatas=metadatas)
        print(f"✅ 已添加 {len(documents)} 条到Chroma（集合：{self.collection_name}）")
        return len(documents)

    # ============================================
    # 检索
    # ============================================
    def search(
        self,
        query: str,
        top_k: int = 3,
        where: Optional[Dict] = None,
    ) -> List[Dict]:
        """检索最相似的 top_k 条

        Returns:
            [{"text", "distance", "similarity", "id", "metadata"}]
        """
        total = self.collection.count()
        if total == 0:
            return []

        n_results = max(1, min(top_k, total))
        kwargs = {"query_texts": [query], "n_results": n_results}
        if where:
            kwargs["where"] = where

        results = self.collection.query(**kwargs)
        documents = (results.get("documents") or [[]])[0] or []
        distances = (results.get("distances") or [[]])[0] or []
        ids = (results.get("ids") or [[]])[0] or []
        metadatas = (results.get("metadatas") or [[]])[0] or []

        output: List[Dict] = []
        for i in range(len(documents)):
            distance = float(distances[i]) if i < len(distances) else 0.0
            output.append(
                {
                    "text": documents[i],
                    "distance": distance,
                    "similarity": max(0.0, min(1.0, 1.0 - distance)),
                    "id": ids[i] if i < len(ids) else f"result_{i}",
                    "metadata": metadatas[i] if i < len(metadatas) and metadatas[i] else {},
                }
            )
        return output

    # ============================================
    # 查询 / 删除 / 统计
    # ============================================
    def get_all(self) -> List[str]:
        """获取所有文档"""
        data = self.collection.get(include=["documents"])
        return data.get("documents") or []

    def get_metadatas(self) -> List[Dict]:
        """获取所有文档的 metadata"""
        data = self.collection.get(include=["metadatas"])
        return [m or {} for m in (data.get("metadatas") or [])]

    def get_by_where(self, where: Dict) -> List[Dict]:
        """按 metadata 条件获取文档（按 chunk_index 排序）"""
        data = self.collection.get(where=where, include=["documents", "metadatas"])
        ids = data.get("ids") or []
        documents = data.get("documents") or []
        metadatas = data.get("metadatas") or []
        rows: List[Dict] = []
        for i in range(len(ids)):
            rows.append(
                {
                    "id": ids[i],
                    "text": documents[i] if i < len(documents) else "",
                    "metadata": metadatas[i] if i < len(metadatas) and metadatas[i] else {},
                }
            )
        rows.sort(key=lambda r: r["metadata"].get("chunk_index", 0))
        return rows

    def update_metadata(self, where: Dict, updates: Dict) -> int:
        """按 metadata 条件批量合并更新 metadata（如补充 owner 归属）"""
        data = self.collection.get(where=where, include=["metadatas"])
        ids = data.get("ids") or []
        metadatas = data.get("metadatas") or []
        if not ids:
            return 0
        new_metadatas = []
        for md in metadatas:
            merged = dict(md or {})
            merged.update(updates or {})
            new_metadatas.append(merged)
        self.collection.update(ids=ids, metadatas=new_metadatas)
        return len(ids)

    def delete_by_where(self, where: Dict) -> int:
        """按 metadata 条件删除文档，返回删除条数"""
        data = self.collection.get(where=where, include=[])
        ids = data.get("ids") or []
        if ids:
            self.collection.delete(ids=ids)
        return len(ids)

    def delete(self, ids: List[str]):
        """按 ID 删除文档"""
        if ids:
            self.collection.delete(ids=ids)

    def clear(self):
        """清空集合"""
        all_ids = self.collection.get()["ids"]
        if all_ids:
            self.collection.delete(ids=all_ids)
            print(f"✅ 已清空 {len(all_ids)} 条（集合：{self.collection_name}）")

    def count(self) -> int:
        """获取文档数量"""
        return self.collection.count()
