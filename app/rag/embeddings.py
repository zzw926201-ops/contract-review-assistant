# app/rag/embeddings.py
"""BGE Embedding 封装（与 day05 / day06 文档一致，供 Chroma 集合绑定）"""
from typing import Dict

from chromadb.utils import embedding_functions

from app.config import config

# 同一个模型只创建一个 Embedding 函数实例（多个集合共享，避免重复加载模型）
_EMBEDDING_FUNCTIONS: Dict[str, object] = {}


def create_embedding_function():
    """创建/复用 Chroma 用的 SentenceTransformer Embedding 函数（BGE-small-zh）"""
    model_name = config.EMBEDDING_MODEL
    if model_name not in _EMBEDDING_FUNCTIONS:
        _EMBEDDING_FUNCTIONS[model_name] = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=model_name,
            normalize_embeddings=True,
        )
    return _EMBEDDING_FUNCTIONS[model_name]
