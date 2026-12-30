# app/config.py
import os
from pathlib import Path

from dotenv import load_dotenv

# 统一加载项目根目录的 .env 文件中的环境变量
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def _resolve_project_path(value: str) -> str:
    """相对路径按项目根目录解析，绝对路径原样返回"""
    path = Path(value)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return str(path.resolve())


class Config:
    """应用配置 - 集中管理所有配置项"""

    # ==========================================
    # 大模型配置（DeepSeek 走 OpenAI 兼容接口）
    # ==========================================
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    # 兼容 BASE_URL / DEEPSEEK_BASE_URL 两种命名
    BASE_URL = (
        os.getenv("BASE_URL")
        or os.getenv("DEEPSEEK_BASE_URL")
        or "https://api.deepseek.com/v1"
    )

    # ==========================================
    # 服务器配置
    # ==========================================
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", 8001))

    # ==========================================
    # 对话/生成配置
    # ==========================================
    MAX_HISTORY = int(os.getenv("MAX_HISTORY", 20))
    DEFAULT_TEMPERATURE = float(os.getenv("DEFAULT_TEMPERATURE", 0.2))

    # ==========================================
    # Embedding / Chroma 配置
    # ==========================================
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
    CHROMA_DB_DIR = _resolve_project_path(os.getenv("CHROMA_DB_DIR") or "chroma_db")
    # 两个集合：法规依据库 / 上传合同条款库
    REGULATIONS_COLLECTION = os.getenv("REGULATIONS_COLLECTION", "regulations")
    CONTRACTS_COLLECTION = os.getenv("CONTRACTS_COLLECTION", "contracts")

    # ==========================================
    # 合同审查 / 依据库配置
    # ==========================================
    REGULATIONS_DIR = _resolve_project_path(
        os.getenv("REGULATIONS_DIR") or "app/knowledge_base"
    )
    REG_RETRIEVAL_TOP_K = int(os.getenv("REG_RETRIEVAL_TOP_K", 3))
    REG_SIMILARITY_THRESHOLD = float(os.getenv("REG_SIMILARITY_THRESHOLD", 0.35))
    MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", 10))
    REPORTS_DIR = _resolve_project_path(os.getenv("REPORTS_DIR") or "data/reports")
    UPLOADS_DIR = _resolve_project_path(os.getenv("UPLOADS_DIR") or "data/uploads")

    # 合同文件索引（contract_id -> 基本信息）
    CONTRACTS_INDEX_FILE = str(Path(REPORTS_DIR).parent / "contracts.json")
    # 账号、登录令牌、Agent 会话与消息（SQLite）
    APP_DB_FILE = _resolve_project_path(
        os.getenv("APP_DB_FILE") or str(Path(REPORTS_DIR).parent / "app.db")
    )

    # 单次审查最多处理的条款数（避免超长合同调用过多次大模型）
    MAX_REVIEW_CLAUSES = int(os.getenv("MAX_REVIEW_CLAUSES", 30))

    # ==========================================
    # 验证配置
    # ==========================================
    @classmethod
    def validate(cls) -> bool:
        """验证必要的配置是否已设置"""
        if not cls.DEEPSEEK_API_KEY:
            print("⚠️ 警告：DEEPSEEK_API_KEY 未设置")
            return False
        return True


# 创建全局配置实例
config = Config()
