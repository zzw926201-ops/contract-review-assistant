# app/main.py
"""企业合同审查与风险提示助手 —— FastAPI 入口

核心功能：账号登录、合同上传、条款抽取、风险点识别、引用依据、修改建议
技术栈：FastAPI + LangChain + Chroma + 结构化输出 + Streamlit
"""
import sys
import uuid
from datetime import datetime
from pathlib import Path

# 确保无论从哪个目录启动，都使用项目根目录下的 app 包
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import uvicorn
from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.auth import (
    db,
    extract_token,
    hash_password,
    issue_token,
    require_user,
    validate_credentials,
    verify_password,
)
from app.config import config
from app.core.responses import register_exception_handlers, success_response

# 创建 FastAPI 应用
app = FastAPI(
    title="企业合同审查与风险提示助手",
    description=(
        "基于 FastAPI + LangChain + Chroma + 结构化输出："
        "账号登录 → 合同上传 → 条款抽取 → 风险点识别 → 引用依据 → 修改建议"
    ),
    version="1.1.0",
)

# 允许本地前端/调试调用
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册统一异常处理器（{code, msg, data}）
register_exception_handlers(app)

# ============================================
# 服务初始化
# ============================================
contract_service = None
review_service = None
agent_service = None

try:
    from app.services.contract_service import ContractService

    contract_service = ContractService()
except Exception as e:  # pragma: no cover
    print(f"⚠️ 合同服务初始化失败: {e}")

if config.validate():
    try:
        from app.services.review_service import ReviewService

        review_service = ReviewService(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.BASE_URL,
            model=config.DEEPSEEK_MODEL,
        )
    except Exception as e:  # pragma: no cover
        review_service = None
        print(f"⚠️ 审查服务初始化失败: {e}")

    # 合同审查 Agent 服务（失败不影响原有接口）
    try:
        from app.agent.agent_service import AgentService

        agent_service = AgentService(
            contract_service=contract_service,
            review_service=review_service,
        )
        print("✅ Agent 服务已就绪")
    except Exception as e:  # pragma: no cover
        agent_service = None
        print(f"⚠️ Agent 服务初始化失败: {e}")
else:
    print("⚠️ 未设置 DEEPSEEK_API_KEY，请在 .env 中配置")


# ============================================
# 请求模型
# ============================================
class AuthRequest(BaseModel):
    """注册 / 登录请求体"""

    username: str = Field(..., min_length=1, max_length=64, description="用户名")
    password: str = Field(..., min_length=1, max_length=128, description="密码")


class ReviewRequest(BaseModel):
    """合同审查请求体"""

    contract_id: str = Field(..., min_length=1, max_length=64, description="合同ID")
    top_k: int | None = Field(None, ge=1, le=10, description="每条条款检索依据条数")
    temperature: float | None = Field(None, ge=0, le=2, description="温度参数")


class RegulationSearchRequest(BaseModel):
    """依据库检索请求体"""

    query: str = Field(..., min_length=1, max_length=500, description="检索问题/条款文本")
    top_k: int = Field(3, ge=1, le=10, description="返回条数")


class AgentChatRequest(BaseModel):
    """Agent 对话请求体"""

    message: str = Field(..., min_length=1, max_length=1500, description="用户消息")
    session_id: str | None = Field(None, description="会话ID，可选（不带则自动新建会话）")


class AgentSessionCreateRequest(BaseModel):
    """新建 Agent 会话请求体"""

    title: str | None = Field(None, max_length=60, description="会话标题，可选")


# ============================================
# 基础接口
# ============================================
@app.get("/")
def root():
    return success_response(
        data={
            "service": "企业合同审查与风险提示助手",
            "version": "1.1.0",
            "status": "running",
        }
    )


@app.get("/health")
def health():
    return success_response(data={"status": "healthy"})


# ============================================
# 账号接口
# ============================================
@app.post("/api/auth/register")
def auth_register(request: AuthRequest):
    """用户名 + 密码注册；首个注册账号继承历史合同与审查报告"""
    username = (request.username or "").strip()
    err = validate_credentials(username, request.password)
    if err:
        raise HTTPException(status_code=400, detail=err)
    if db.get_user_with_hash(username) is not None:
        raise HTTPException(status_code=409, detail="用户名已存在")
    user_id = uuid.uuid4().hex[:16]
    user = db.create_user(user_id, username, hash_password(request.password))
    if user is None:
        raise HTTPException(status_code=409, detail="用户名已存在")

    # 首个注册账号：把无归属的旧合同（及对应报告）迁移到该账号
    if db.count_users() == 1 and db.get_meta("legacy_migrated") != "1":
        migrated = 0
        if contract_service is not None:
            try:
                migrated = len(contract_service.migrate_legacy_owner(user["id"]))
            except Exception as e:  # pragma: no cover
                print(f"⚠️ 历史合同迁移失败: {e}")
        db.set_meta("legacy_migrated", "1")
        print(f"✅ 首个账号 {username} 已继承历史合同 {migrated} 份")

    token = issue_token(user["id"])
    return success_response(data={"token": token, "user": user}, msg="注册成功")


@app.post("/api/auth/login")
def auth_login(request: AuthRequest):
    """用户名 + 密码登录，返回登录令牌"""
    username = (request.username or "").strip()
    row = db.get_user_with_hash(username)
    if not row or not verify_password(request.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    user = {"id": row["id"], "username": row["username"], "created_at": row["created_at"]}
    token = issue_token(user["id"])
    return success_response(data={"token": token, "user": user}, msg="登录成功")


@app.get("/api/auth/me")
def auth_me(user: dict = Depends(require_user)):
    """获取当前登录用户信息"""
    return success_response(data={"user": user})


@app.post("/api/auth/logout")
def auth_logout(
    authorization: str | None = Header(default=None),
    user: dict = Depends(require_user),
):
    """退出登录：吊销当前令牌"""
    token = extract_token(authorization)
    if token:
        db.delete_token(token)
    return success_response(msg="已退出登录")


# ============================================
# 依据库接口（全局共享）
# ============================================
@app.get("/api/regulations/status")
def regulations_status():
    """法规/审查依据库（Chroma regulations 集合）状态"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化，请检查 DEEPSEEK_API_KEY")
    return success_response(data=review_service.regulations_status())


@app.post("/api/regulations/reload")
def regulations_reload():
    """重新读取 app/knowledge_base 目录并重建 Chroma regulations 集合"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化，请检查 DEEPSEEK_API_KEY")
    count = review_service.reload_regulations()
    return success_response(
        msg="依据库已重新加载",
        data={"loaded": count, **review_service.regulations_status()},
    )


@app.post("/api/regulations/search")
def regulations_search(request: RegulationSearchRequest):
    """仅检索依据库（不调用大模型），用于验证引用依据检索效果"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化，请检查 DEEPSEEK_API_KEY")
    results = review_service.search_regulations(request.query, top_k=request.top_k)
    return success_response(
        data={"query": request.query, "count": len(results), "results": results}
    )


# ============================================
# 合同接口（按账号隔离）
# ============================================
@app.post("/api/contracts/upload")
async def upload_contract(file: UploadFile = File(...), user: dict = Depends(require_user)):
    """上传合同文件（PDF/DOCX/TXT/MD）：解析 → 条款切分 → 写入 Chroma"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    filename = file.filename or "unnamed"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传的文件为空")
    try:
        info = contract_service.upload_contract(filename, content, owner=user["id"])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"合同解析失败: {e}")
    return success_response(data=info, msg="合同上传并解析成功")


@app.get("/api/contracts")
def list_contracts(user: dict = Depends(require_user)):
    """当前账号已上传合同列表"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    items = contract_service.list_contracts(owner=user["id"])
    return success_response(data={"count": len(items), "contracts": items})


@app.get("/api/contracts/{contract_id}/clauses")
def get_contract_clauses(contract_id: str, user: dict = Depends(require_user)):
    """查看合同切分后的条款"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    info = contract_service.get_contract(contract_id, owner=user["id"])
    if info is None:
        raise HTTPException(status_code=404, detail="合同不存在")
    clauses = contract_service.get_clauses(contract_id, owner=user["id"])
    return success_response(
        data={"contract": info, "count": len(clauses), "clauses": clauses}
    )


@app.get("/api/contracts/{contract_id}")
def get_contract(contract_id: str, user: dict = Depends(require_user)):
    """查看单个合同信息与条款"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    info = contract_service.get_contract(contract_id, owner=user["id"])
    if info is None:
        raise HTTPException(status_code=404, detail="合同不存在")
    clauses = contract_service.get_clauses(contract_id, owner=user["id"])
    return success_response(data={"contract": info, "clauses": clauses})


@app.delete("/api/contracts/{contract_id}")
def delete_contract(contract_id: str, user: dict = Depends(require_user)):
    """删除合同（Chroma 条款 + 审查报告 + 原始文件）"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    try:
        result = contract_service.delete_contract(contract_id, owner=user["id"])
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return success_response(data=result, msg="合同已删除")


# ============================================
# 审查接口（按账号隔离）
# ============================================
@app.post("/api/review")
def review_contract(request: ReviewRequest, user: dict = Depends(require_user)):
    """对已上传合同执行智能审查：条款抽取 → 引用依据检索 → 风险识别 → 修改建议"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化，请检查 DEEPSEEK_API_KEY")
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    info = contract_service.get_contract(request.contract_id, owner=user["id"])
    if info is None:
        raise HTTPException(status_code=404, detail="合同不存在")
    try:
        report = review_service.review(
            contract_id=request.contract_id,
            top_k=request.top_k,
            temperature=request.temperature,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"合同审查失败: {e}")

    # 回写合同索引中的最近审查信息
    try:
        contract_service.update_review_summary(
            contract_id=report.contract_id,
            overall_risk_level=report.overall_risk_level,
            risk_count=len(report.risks),
            review_time=report.created_at,
            owner=user["id"],
        )
    except Exception as e:  # pragma: no cover
        print(f"⚠️ 更新合同审查摘要失败: {e}")

    return success_response(data=report.model_dump(), msg="合同审查完成")


@app.get("/api/reviews")
def list_reviews(user: dict = Depends(require_user)):
    """当前账号已生成的审查报告摘要列表"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化")
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    owned_ids = {c["contract_id"] for c in contract_service.list_contracts(owner=user["id"])}
    items = review_service.list_reports(contract_ids=owned_ids)
    return success_response(data={"count": len(items), "reports": items})


@app.get("/api/reviews/{contract_id}")
def get_review(contract_id: str, user: dict = Depends(require_user)):
    """获取某合同最近一次的审查报告"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化")
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    info = contract_service.get_contract(contract_id, owner=user["id"])
    if info is None:
        raise HTTPException(status_code=404, detail="合同不存在")
    report = review_service.get_report(contract_id)
    if report is None:
        raise HTTPException(status_code=404, detail="该合同尚未生成审查报告")
    return success_response(data=report)


# ============================================
# Agent 对话接口（历史会话按账号持久化）
# ============================================
@app.get("/api/agent/sessions")
def agent_sessions(user: dict = Depends(require_user)):
    """当前账号的历史对话列表（按最近更新倒序）"""
    sessions = db.list_sessions(user["id"])
    return success_response(data={"count": len(sessions), "sessions": sessions})


@app.post("/api/agent/sessions")
def agent_session_create(
    request: AgentSessionCreateRequest | None = None,
    user: dict = Depends(require_user),
):
    """新建一个空对话"""
    session_id = uuid.uuid4().hex
    title = ((request.title if request else None) or "新对话").strip()[:60] or "新对话"
    session = db.create_session(session_id, user["id"], title)
    return success_response(data={"session": session}, msg="已创建新对话")


@app.get("/api/agent/sessions/{session_id}/messages")
def agent_session_messages(session_id: str, user: dict = Depends(require_user)):
    """读取当前账号某个历史对话的全部消息"""
    session = db.get_session(session_id)
    if not session or session.get("user_id") != user["id"]:
        raise HTTPException(status_code=404, detail="对话不存在")
    messages = db.list_messages(session_id, user["id"])
    return success_response(
        data={"session": session, "count": len(messages), "messages": messages}
    )


@app.delete("/api/agent/sessions/{session_id}")
def agent_session_delete(session_id: str, user: dict = Depends(require_user)):
    """删除当前账号的某个历史对话"""
    session = db.get_session(session_id)
    if not session or session.get("user_id") != user["id"]:
        raise HTTPException(status_code=404, detail="对话不存在")
    db.delete_session(session_id, user["id"])
    if agent_service is not None:
        agent_service.delete_session(session_id)
    return success_response(msg="对话已删除")


@app.post("/api/agent/chat")
def agent_chat(request: AgentChatRequest, user: dict = Depends(require_user)):
    """Agent 对话：自主调用合同/依据/审查工具，返回回答与工具调用轨迹，并持久化历史"""
    if agent_service is None:
        raise HTTPException(status_code=503, detail="Agent 服务未初始化，请检查 DEEPSEEK_API_KEY")

    session_id = (request.session_id or "").strip()
    if session_id:
        session = db.get_session(session_id)
        if not session or session.get("user_id") != user["id"]:
            raise HTTPException(status_code=404, detail="对话不存在或无权访问")
    else:
        session_id = uuid.uuid4().hex
        session = db.create_session(session_id, user["id"], "新对话")

    # 读取该会话已有历史消息：后端重启后用于恢复多轮上下文
    history = db.list_messages(session_id, user["id"])
    history_payload = [{"role": m["role"], "content": m["content"]} for m in history]

    try:
        result = agent_service.chat(
            session_id=session_id,
            message=request.message,
            user_id=user["id"],
            history=history_payload,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent 对话异常: {e}")

    # 持久化本轮问答
    db.add_message(session_id, user["id"], "user", request.message)
    db.add_message(
        session_id,
        user["id"],
        "assistant",
        result.get("reply", ""),
        result.get("trace") or [],
    )
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    title = (session.get("title") or "新对话").strip()
    if title == "新对话":
        title = " ".join(request.message.split())[:30] or "新对话"
        db.update_session(session_id, user["id"], title=title, updated_at=now)
    else:
        db.update_session(session_id, user["id"], updated_at=now)

    result["session_id"] = session_id
    result["title"] = title
    return success_response(data=result)


if __name__ == "__main__":
    if contract_service is not None:
        print(
            f"✅ 合同条款库就绪：Chroma 集合 {config.CONTRACTS_COLLECTION}"
            f"（{contract_service.store.count()} 条）"
        )
    if review_service is not None:
        print(
            f"✅ 法规依据库就绪：{review_service.regulation_store.count()} 条"
            f"（Chroma 集合 {config.REGULATIONS_COLLECTION}）"
        )
    print(f"🚀 启动：uvicorn app.main:app --reload --port {config.PORT}")
    uvicorn.run(app, host=config.HOST, port=config.PORT)
