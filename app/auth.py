# app/auth.py
"""账号密码哈希、登录令牌与 FastAPI 鉴权依赖"""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Header, HTTPException

from app.db import Database

# 全局数据库实例（用户 / 令牌 / Agent 会话与消息）
db = Database()

_PBKDF2_ITERATIONS = 260_000
_TOKEN_DAYS = 30


# ============================================
# 密码哈希
# ============================================
def hash_password(password: str) -> str:
    """PBKDF2-HMAC-SHA256 加盐哈希，格式：pbkdf2_sha256$迭代次数$盐$哈希"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", (password or "").encode("utf-8"), salt.encode("ascii"), _PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, expected = (stored or "").split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            (password or "").encode("utf-8"),
            salt.encode("ascii"),
            int(iterations),
        ).hex()
        return hmac.compare_digest(digest, expected)
    except Exception:
        return False


# ============================================
# 凭证校验
# ============================================
_USERNAME_RE = re.compile(r"^[^\s]{2,32}$")


def validate_credentials(username: str, password: str) -> Optional[str]:
    """返回错误提示；校验通过返回 None"""
    name = (username or "").strip()
    if not _USERNAME_RE.match(name):
        return "用户名需为 2~32 个字符，且不能包含空格"
    if not password or len(password) < 6:
        return "密码至少 6 位"
    if len(password) > 64:
        return "密码不能超过 64 位"
    return None


# ============================================
# 登录令牌
# ============================================
def issue_token(user_id: str) -> str:
    """生成随机登录令牌并落库（默认 30 天有效）"""
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(days=_TOKEN_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    db.purge_expired_tokens()
    db.create_token(token, user_id, expires_at)
    return token


def extract_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return authorization.strip()


def require_user(authorization: Optional[str] = Header(default=None)) -> dict:
    """FastAPI 依赖：从 Authorization: Bearer <token> 解析当前登录用户"""
    token = extract_token(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="请先登录")
    user = db.get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return user
