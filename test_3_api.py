"""测试3：FastAPI 接口测试（TestClient，不调用大模型）

验证：健康检查、依据库状态/检索、合同上传、条款查看、合同列表、删除、统一错误响应

运行：python test_3_api.py
"""
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parent
sample = ROOT / "samples" / "采购合同_示例.txt"

with TestClient(app) as client:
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

    # 4) 上传合同（multipart 表单）
    content = sample.read_bytes()
    resp = client.post(
        "/api/contracts/upload",
        files={"file": (sample.name, content, "text/plain")},
    )
    payload = resp.json()
    print("POST /api/contracts/upload ->", resp.status_code, payload["msg"], payload.get("data"))
    assert resp.status_code == 200 and payload["code"] == 0
    contract_id = payload["data"]["contract_id"]
    assert payload["data"]["clause_count"] >= 8

    # 5) 合同列表
    resp = client.get("/api/contracts")
    contracts = resp.json()["data"]["contracts"]
    print("GET /api/contracts ->", len(contracts), "份")
    assert any(c["contract_id"] == contract_id for c in contracts)

    # 6) 查看条款
    resp = client.get(f"/api/contracts/{contract_id}/clauses")
    clauses = resp.json()["data"]["clauses"]
    print(f"GET /api/contracts/{contract_id}/clauses ->", len(clauses), "条")
    assert len(clauses) >= 8

    # 7) 参数校验失败 → 400 统一结构
    resp = client.post("/api/contracts/upload", files={"file": ("bad.exe", b"abc", "application/octet-stream")})
    print("POST /api/contracts/upload（不支持的类型）->", resp.status_code, resp.json()["msg"])
    assert resp.status_code == 400 and resp.json()["code"] == 400

    # 8) 不存在的合同 → 404 统一结构
    resp = client.get("/api/contracts/not-exist/clauses")
    print("GET /api/contracts/not-exist/clauses ->", resp.status_code, resp.json()["msg"])
    assert resp.status_code == 404 and resp.json()["code"] == 404

    # 9) 删除测试合同
    resp = client.delete(f"/api/contracts/{contract_id}")
    print("DELETE /api/contracts/... ->", resp.status_code, resp.json()["msg"])
    assert resp.status_code == 200 and resp.json()["code"] == 0

    # 10) 删除后不存在
    resp = client.get(f"/api/contracts/{contract_id}")
    assert resp.status_code == 404

print("\n✅ API 接口测试通过")
