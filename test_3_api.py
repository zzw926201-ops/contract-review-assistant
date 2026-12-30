"""测试3：FastAPI 接口测试（TestClient，不调用大模型）

验证：健康检查、依据库状态/检索、账号注册/登录与鉴权、合同上传、条款查看、合同列表、
账号隔离、Agent 会话接口、删除、统一错误响应

运行：python test_3_api.py
"""
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parent
sample = ROOT / "samples" / "采购合同_示例.txt"

USERNAME = "test3_demo"
PASSWORD = "test3_pass_123"
OTHER_PREFIX = "test3_other_"


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login_or_register(client: TestClient, username: str, password: str) -> str:
    """注册（已存在则登录），返回令牌"""
    resp = client.post("/api/auth/register", json={"username": username, "password": password})
    if resp.status_code == 409:
        resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200 and resp.json()["code"] == 0, resp.text
    return resp.json()["data"]["token"]


with TestClient(app) as client:
    # 0) 账号：注册 / 登录并获取令牌；未带令牌访问受保护接口返回 401
    token = login_or_register(client, USERNAME, PASSWORD)
    headers = auth_headers(token)
    resp = client.get("/api/auth/me", headers=headers)
    assert resp.status_code == 200 and resp.json()["data"]["user"]["username"] == USERNAME
    print("账号登录 ->", USERNAME)

    resp = client.get("/api/contracts")
    print("GET /api/contracts（未带令牌）->", resp.status_code)
    assert resp.status_code == 401 and resp.json()["code"] == 401

    # 1) 基础接口
    resp = client.get("/health")
    print("GET /health ->", resp.status_code, resp.json())
    assert resp.status_code == 200 and resp.json()["code"] == 0

    # 2) 依据库状态
    resp = client.get("/api/regulations/status")
    print("GET /api/regulations/status ->", resp.status_code, resp.json()["data"]["document_count"], "条")
    assert resp.status_code == 200 and resp.json()["code"] == 0
    assert resp.json()["data"]["document_count"] > 0

    # 3) 依据库检索
    resp = client.post(
        "/api/regulations/search",
        json={"query": "逾期交付违约金 过高", "top_k": 3},
    )
    data = resp.json()["data"]
    print("POST /api/regulations/search ->", data["count"], "条")
    for item in data["results"]:
        print(f"   - [{item['similarity']:.3f}] 《{item['law_name']}》{item['article']}")
    assert resp.status_code == 200 and data["count"] >= 1

    # 4) 上传合同（multipart 表单，需携带令牌）
    content = sample.read_bytes()
    resp = client.post(
        "/api/contracts/upload",
        headers=headers,
        files={"file": (sample.name, content, "text/plain")},
    )
    payload = resp.json()
    print("POST /api/contracts/upload ->", resp.status_code, payload["msg"], payload.get("data"))
    assert resp.status_code == 200 and payload["code"] == 0
    contract_id = payload["data"]["contract_id"]
    assert payload["data"]["clause_count"] >= 8

    # 5) 合同列表
    resp = client.get("/api/contracts", headers=headers)
    contracts = resp.json()["data"]["contracts"]
    print("GET /api/contracts ->", len(contracts), "份")
    assert any(c["contract_id"] == contract_id for c in contracts)

    # 6) 查看条款
    resp = client.get(f"/api/contracts/{contract_id}/clauses", headers=headers)
    clauses = resp.json()["data"]["clauses"]
    print(f"GET /api/contracts/{contract_id}/clauses ->", len(clauses), "条")
    assert len(clauses) >= 8

    # 7) 账号隔离：第二个账号看不到、读不到、删不掉第一个账号的合同
    other_user = OTHER_PREFIX + uuid.uuid4().hex[:8]
    other_token = login_or_register(client, other_user, PASSWORD)
    other_headers = auth_headers(other_token)
    resp = client.get("/api/contracts", headers=other_headers)
    assert all(c["contract_id"] != contract_id for c in resp.json()["data"]["contracts"])
    resp = client.get(f"/api/contracts/{contract_id}", headers=other_headers)
    assert resp.status_code == 404
    resp = client.delete(f"/api/contracts/{contract_id}", headers=other_headers)
    assert resp.status_code == 404
    print("账号隔离（第二账号访问他人合同）-> 列表不可见 / 详情 404 / 删除 404")

    # 8) Agent 会话接口（不调用大模型）：新建 / 列表 / 消息 / 越权 / 删除
    resp = client.post("/api/agent/sessions", headers=headers, json={})
    assert resp.status_code == 200 and resp.json()["code"] == 0
    session_id = resp.json()["data"]["session"]["id"]
    resp = client.get("/api/agent/sessions", headers=headers)
    assert any(s["id"] == session_id for s in resp.json()["data"]["sessions"])
    resp = client.get(f"/api/agent/sessions/{session_id}/messages", headers=headers)
    assert resp.status_code == 200 and resp.json()["data"]["messages"] == []
    resp = client.get(f"/api/agent/sessions/{session_id}/messages", headers=other_headers)
    assert resp.status_code == 404
    resp = client.delete(f"/api/agent/sessions/{session_id}", headers=headers)
    assert resp.status_code == 200 and resp.json()["code"] == 0
    print("Agent 会话接口（新建 / 列表 / 消息 / 越权 404 / 删除）-> 通过")

    # 9) 参数校验失败 → 400 统一结构
    resp = client.post(
        "/api/contracts/upload",
        headers=headers,
        files={"file": ("bad.exe", b"abc", "application/octet-stream")},
    )
    print("POST /api/contracts/upload（不支持的类型）->", resp.status_code, resp.json()["msg"])
    assert resp.status_code == 400 and resp.json()["code"] == 400

    # 10) 不存在的合同 → 404 统一结构
    resp = client.get("/api/contracts/not-exist/clauses", headers=headers)
    print("GET /api/contracts/not-exist/clauses ->", resp.status_code, resp.json()["msg"])
    assert resp.status_code == 404 and resp.json()["code"] == 404

    # 11) 删除测试合同
    resp = client.delete(f"/api/contracts/{contract_id}", headers=headers)
    print("DELETE /api/contracts/... ->", resp.status_code, resp.json()["msg"])
    assert resp.status_code == 200 and resp.json()["code"] == 0

    # 12) 删除后不存在
    resp = client.get(f"/api/contracts/{contract_id}", headers=headers)
    assert resp.status_code == 404

print("\n✅ API 接口测试通过")
