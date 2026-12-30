# app/db.py
"""SQLite 本地存储：账号、登录令牌、Agent 对话会话与消息

仅使用 Python 标准库 sqlite3，无需额外依赖。
"""
import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import config


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """应用 SQLite 数据库（每次操作独立连接，线程安全）"""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = Path(db_path or config.APP_DB_FILE)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_lock = threading.Lock()
        self.init_schema()

    # ============================================
    # 连接与建表
    # ============================================
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_schema(self) -> None:
        with self._init_lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id TEXT PRIMARY KEY,
                        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                        password_hash TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS auth_tokens (
                        token TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS agent_sessions (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        title TEXT NOT NULL DEFAULT '新对话',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS agent_messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        user_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        trace_json TEXT NOT NULL DEFAULT '[]',
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (session_id) REFERENCES agent_sessions(id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS app_meta (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_tokens_user ON auth_tokens(user_id);
                    CREATE INDEX IF NOT EXISTS idx_sessions_user ON agent_sessions(user_id, updated_at);
                    CREATE INDEX IF NOT EXISTS idx_messages_session ON agent_messages(session_id, id);
                    """
                )
                conn.commit()
            finally:
                conn.close()

    # ============================================
    # 元信息
    # ============================================
    def get_meta(self, key: str, default: Optional[str] = None) -> Optional[str]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default
        finally:
            conn.close()

    def set_meta(self, key: str, value: str) -> None:
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO app_meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
            conn.commit()
        finally:
            conn.close()

    # ============================================
    # 用户
    # ============================================
    @staticmethod
    def _public_user(row: sqlite3.Row) -> Dict[str, Any]:
        return {"id": row["id"], "username": row["username"], "created_at": row["created_at"]}

    def count_users(self) -> int:
        conn = self._connect()
        try:
            row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
            return int(row["n"]) if row else 0
        finally:
            conn.close()

    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._public_user(row) if row else None
        finally:
            conn.close()

    def get_user_with_hash(self, username: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
                ((username or "").strip(),),
            ).fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "username": row["username"],
                "created_at": row["created_at"],
                "password_hash": row["password_hash"],
            }
        finally:
            conn.close()

    def create_user(self, user_id: str, username: str, password_hash: str) -> Optional[Dict[str, Any]]:
        """创建用户，用户名已存在时返回 None"""
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO users(id, username, password_hash, created_at) VALUES(?, ?, ?, ?)",
                (user_id, username, password_hash, _now()),
            )
            conn.commit()
            return self.get_user(user_id)
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()

    # ============================================
    # 登录令牌
    # ============================================
    def create_token(self, token: str, user_id: str, expires_at: str) -> None:
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO auth_tokens(token, user_id, created_at, expires_at) VALUES(?, ?, ?, ?)",
                (token, user_id, _now(), expires_at),
            )
            conn.commit()
        finally:
            conn.close()

    def get_user_by_token(self, token: str) -> Optional[Dict[str, Any]]:
        """根据未过期的 token 返回用户信息"""
        if not token:
            return None
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT u.* FROM auth_tokens t JOIN users u ON u.id = t.user_id "
                "WHERE t.token = ? AND t.expires_at > ?",
                (token, _now()),
            ).fetchone()
            return self._public_user(row) if row else None
        finally:
            conn.close()

    def delete_token(self, token: str) -> None:
        conn = self._connect()
        try:
            conn.execute("DELETE FROM auth_tokens WHERE token = ?", (token,))
            conn.commit()
        finally:
            conn.close()

    def purge_expired_tokens(self) -> None:
        conn = self._connect()
        try:
            conn.execute("DELETE FROM auth_tokens WHERE expires_at <= ?", (_now(),))
            conn.commit()
        finally:
            conn.close()

    # ============================================
    # Agent 会话
    # ============================================
    @staticmethod
    def _session_dict(row: sqlite3.Row, message_count: Optional[int] = None) -> Dict[str, Any]:
        data = {
            "id": row["id"],
            "user_id": row["user_id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        if message_count is not None:
            data["message_count"] = message_count
        return data

    def create_session(self, session_id: str, user_id: str, title: str = "新对话") -> Dict[str, Any]:
        now = _now()
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO agent_sessions(id, user_id, title, created_at, updated_at) VALUES(?, ?, ?, ?, ?)",
                (session_id, user_id, title or "新对话", now, now),
            )
            conn.commit()
            return {
                "id": session_id,
                "user_id": user_id,
                "title": title or "新对话",
                "created_at": now,
                "updated_at": now,
                "message_count": 0,
            }
        finally:
            conn.close()

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM agent_sessions WHERE id = ?", (session_id,)).fetchone()
            return self._session_dict(row) if row else None
        finally:
            conn.close()

    def list_sessions(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT s.*, (SELECT COUNT(*) FROM agent_messages m WHERE m.session_id = s.id) AS message_count "
                "FROM agent_sessions s WHERE s.user_id = ? "
                "ORDER BY s.updated_at DESC, s.rowid DESC LIMIT ?",
                (user_id, int(limit)),
            ).fetchall()
            return [self._session_dict(r, message_count=int(r["message_count"] or 0)) for r in rows]
        finally:
            conn.close()

    def update_session(
        self,
        session_id: str,
        user_id: str,
        title: Optional[str] = None,
        updated_at: Optional[str] = None,
    ) -> None:
        fields = []
        values: List[Any] = []
        if title is not None:
            fields.append("title = ?")
            values.append(title)
        if updated_at is not None:
            fields.append("updated_at = ?")
            values.append(updated_at)
        if not fields:
            return
        values.extend([session_id, user_id])
        conn = self._connect()
        try:
            conn.execute(
                f"UPDATE agent_sessions SET {', '.join(fields)} WHERE id = ? AND user_id = ?",
                values,
            )
            conn.commit()
        finally:
            conn.close()

    def delete_session(self, session_id: str, user_id: str) -> bool:
        conn = self._connect()
        try:
            cur = conn.execute(
                "DELETE FROM agent_sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    # ============================================
    # Agent 消息
    # ============================================
    @staticmethod
    def _message_dict(row: sqlite3.Row) -> Dict[str, Any]:
        try:
            trace = json.loads(row["trace_json"] or "[]")
            if not isinstance(trace, list):
                trace = []
        except Exception:
            trace = []
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "role": row["role"],
            "content": row["content"],
            "trace": trace,
            "created_at": row["created_at"],
        }

    def add_message(
        self,
        session_id: str,
        user_id: str,
        role: str,
        content: str,
        trace: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        conn = self._connect()
        try:
            cur = conn.execute(
                "INSERT INTO agent_messages(session_id, user_id, role, content, trace_json, created_at) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                (
                    session_id,
                    user_id,
                    role,
                    content or "",
                    json.dumps(trace or [], ensure_ascii=False),
                    _now(),
                ),
            )
            conn.commit()
            return {
                "id": cur.lastrowid,
                "session_id": session_id,
                "role": role,
                "content": content or "",
                "trace": trace or [],
                "created_at": _now(),
            }
        finally:
            conn.close()

    def list_messages(self, session_id: str, user_id: str) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM agent_messages WHERE session_id = ? AND user_id = ? ORDER BY id ASC",
                (session_id, user_id),
            ).fetchall()
            return [self._message_dict(r) for r in rows]
        finally:
            conn.close()
