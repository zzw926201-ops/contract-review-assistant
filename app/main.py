# app/main.py
"""企业合同审查与风险提示助手 —— FastAPI 入口

核心功能：合同上传、条款抽取、风险点识别、引用依据、修改建议
技术栈：FastAPI + LangChain + Chroma + 结构化输出 + Streamlit
"""
import sys
import uuid
from pathlib import Path

# 确保无论从哪个目录启动，都使用项目根目录下的 app 包
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.config import config
from app.core.responses import register_exception_handlers, success_response

# 创建 FastAPI 应用
app = FastAPI(
    title="企业合同审查与风险提示助手",
    description=(
        "基于 FastAPI + LangChain + Chroma + 结构化输出："
        "合同上传 → 条款抽取 → 风险点识别 → 引用依据 → 修改建议"
    ),
    version="1.0.0",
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
    session_id: str | None = Field(None, description="会话ID，可选")


# ============================================
# 基础接口
# ============================================
@app.get("/")
def root():
    return success_response(
        data={
            "service": "企业合同审查与风险提示助手",
            "version": "1.0.0",
            "status": "running",
        }
    )


@app.get("/health")
def health():
    return success_response(data={"status": "healthy"})


# ============================================
# 依据库接口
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
# 合同接口
# ============================================
@app.post("/api/contracts/upload")
async def upload_contract(file: UploadFile = File(...)):
    """上传合同文件（PDF/DOCX/TXT/MD）：解析 → 条款切分 → 写入 Chroma"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    filename = file.filename or "unnamed"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传的文件为空")
    try:
        info = contract_service.upload_contract(filename, content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"合同解析失败: {e}")
    return success_response(data=info, msg="合同上传并解析成功")


@app.get("/api/contracts")
def list_contracts():
    """已上传合同列表"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    items = contract_service.list_contracts()
    return success_response(data={"count": len(items), "contracts": items})


@app.get("/api/contracts/{contract_id}/clauses")
def get_contract_clauses(contract_id: str):
    """查看合同切分后的条款"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    info = contract_service.get_contract(contract_id)
    clauses = contract_service.get_clauses(contract_id)
    if info is None and not clauses:
        raise HTTPException(status_code=404, detail="合同不存在")
    return success_response(
        data={"contract": info, "count": len(clauses), "clauses": clauses}
    )


@app.get("/api/contracts/{contract_id}")
def get_contract(contract_id: str):
    """查看单个合同信息与条款"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    info = contract_service.get_contract(contract_id)
    if info is None:
        raise HTTPException(status_code=404, detail="合同不存在")
    clauses = contract_service.get_clauses(contract_id)
    return success_response(data={"contract": info, "clauses": clauses})


@app.delete("/api/contracts/{contract_id}")
def delete_contract(contract_id: str):
    """删除合同（Chroma 条款 + 审查报告 + 原始文件）"""
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
    try:
        result = contract_service.delete_contract(contract_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return success_response(data=result, msg="合同已删除")


# ============================================
# 审查接口
# ============================================
@app.post("/api/review")
def review_contract(request: ReviewRequest):
    """对已上传合同执行智能审查：条款抽取 → 引用依据检索 → 风险识别 → 修改建议"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化，请检查 DEEPSEEK_API_KEY")
    if contract_service is None:
        raise HTTPException(status_code=503, detail="合同服务未初始化")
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
        )
    except Exception as e:  # pragma: no cover
        print(f"⚠️ 更新合同审查摘要失败: {e}")

    return success_response(data=report.model_dump(), msg="合同审查完成")


@app.get("/api/reviews")
def list_reviews():
    """已生成的审查报告摘要列表"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化")
    items = review_service.list_reports()
    return success_response(data={"count": len(items), "reports": items})


@app.get("/api/reviews/{contract_id}")
def get_review(contract_id: str):
    """获取某合同最近一次的审查报告"""
    if review_service is None:
        raise HTTPException(status_code=503, detail="审查服务未初始化")
    report = review_service.get_report(contract_id)
    if report is None:
        raise HTTPException(status_code=404, detail="该合同尚未生成审查报告")
    return success_response(data=report)


# ============================================
# Agent 对话接口
# ============================================
@app.post("/api/agent/chat")
def agent_chat(request: AgentChatRequest):
    """Agent 对话：自主调用合同/依据/审查工具，返回回答与工具调用轨迹"""
    if agent_service is None:
        raise HTTPException(status_code=503, detail="Agent 服务未初始化，请检查 DEEPSEEK_API_KEY")
    session_id = request.session_id or uuid.uuid4().hex
    try:
        result = agent_service.chat(session_id=session_id, message=request.message)
        return success_response(data=result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent 对话异常: {e}")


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
