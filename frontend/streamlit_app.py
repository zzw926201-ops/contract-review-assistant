"""企业合同审查与风险提示助手 —— Streamlit 前端

启动方式：
1) 在项目根目录运行：streamlit run frontend\\streamlit_app.py（.streamlit/config.toml 已设置 8502 端口）
2) 指定端口：streamlit run frontend\\streamlit_app.py --server.port 8502

后端地址从 app/config.py 读取（默认 http://127.0.0.1:8001）
"""
import json
import sys
import uuid
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

# 兼容从项目根目录或 frontend 目录启动
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import config

API_BASE = f"http://{config.HOST}:{config.PORT}"

# ---------- 页面配置 ----------
st.set_page_config(
    page_title="企业合同审查与风险提示助手",
    page_icon="📄",
    layout="wide",
)

RISK_LEVELS = ["高", "中", "低"]
RISK_BADGE = {
    "高": ("#d93025", "高风险"),
    "中": ("#e8710a", "中风险"),
    "低": ("#1a73e8", "低风险"),
}


# ---------- API 封装 ----------
def api_get(path: str, timeout: int = 5):
    try:
        resp = requests.get(f"{API_BASE}{path}", timeout=timeout)
        return resp.json()
    except Exception:
        return None


def api_post(path: str, timeout: int = 120, **kwargs):
    try:
        resp = requests.post(f"{API_BASE}{path}", timeout=timeout, **kwargs)
        try:
            return resp.json()
        except Exception:
            return {"code": resp.status_code, "msg": f"HTTP {resp.status_code}", "data": None}
    except Exception as e:
        return {"code": -1, "msg": f"请求失败: {e}", "data": None}


def api_delete(path: str, timeout: int = 60):
    try:
        resp = requests.delete(f"{API_BASE}{path}", timeout=timeout)
        return resp.json()
    except Exception as e:
        return {"code": -1, "msg": f"请求失败: {e}", "data": None}


# ---------- 工具函数 ----------
def build_markdown_report(report: dict) -> str:
    """把审查报告转为 Markdown 文本（用于导出）"""
    lines = [f"# 合同审查报告：{report.get('filename', '')}", ""]
    lines.append(f"- **审查时间**：{report.get('created_at', '')}")
    lines.append(f"- **合同类型**：{report.get('contract_type') or '未识别'}")
    lines.append(f"- **合同当事人**：{'、'.join(report.get('parties') or []) or '未识别'}")
    lines.append(f"- **整体风险等级**：{report.get('overall_risk_level', '')}")
    counts = report.get("risk_counts") or {}
    lines.append(
        f"- **风险统计**：高 {counts.get('高', 0)} / 中 {counts.get('中', 0)} / 低 {counts.get('低', 0)}"
    )
    lines.append(
        f"- **审查模型**：{report.get('model', '')} ｜ 依据库条数：{report.get('knowledge_count', 0)}"
    )
    lines.append("")

    if report.get("summary"):
        lines.append("## 合同概述")
        lines.append(report["summary"])
        lines.append("")

    lines.append("## 一、条款抽取")
    lines.append("")
    lines.append("| 条款号 | 类别 | 标题 | 原文 |")
    lines.append("| --- | --- | --- | --- |")
    for c in report.get("clauses") or []:
        text = (c.get("text") or "").replace("\n", " ").replace("|", "\\|")
        if len(text) > 80:
            text = text[:80] + "…"
        lines.append(
            f"| {c.get('clause_no', '')} | {c.get('clause_type', '')} | {c.get('title', '')} | {text} |"
        )
    lines.append("")

    missing = report.get("missing_clauses") or []
    if missing:
        lines.append("## 二、缺失条款提示")
        lines.append("")
        lines.append("未发现以下关键条款：" + "、".join(missing))
        lines.append("")

    lines.append("## 三、风险点、引用依据与修改建议")
    lines.append("")
    for r in report.get("risks") or []:
        lines.append(
            f"### {r.get('risk_id', '')} 【{r.get('risk_level', '')}风险】"
            f"{r.get('category', '')} · {r.get('clause_no', '')}"
        )
        lines.append("")
        lines.append(f"**风险说明**：{r.get('risk_description', '')}")
        lines.append("")
        if r.get("clause_text"):
            lines.append("**对应条款原文**：")
            lines.append("")
            lines.append("> " + r["clause_text"].replace("\n", "\n> "))
            lines.append("")
        bases = r.get("legal_basis") or []
        if bases:
            lines.append("**引用依据**：")
            lines.append("")
            for b in bases:
                lines.append(
                    f"- 《{b.get('law_name', '')}》{b.get('article', '')}"
                    f"（来源：{b.get('source', '')}，相似度 {float(b.get('similarity', 0)):.2f}）"
                )
                excerpt = (b.get("excerpt") or "").replace("\n", " ")
                lines.append(f"  - {excerpt}")
            lines.append("")
        else:
            lines.append("**引用依据**：未匹配到明确依据")
            lines.append("")
        if r.get("legal_reasoning"):
            lines.append(f"**依据分析**：{r['legal_reasoning']}")
            lines.append("")
        lines.append(f"**修改建议**：{r.get('suggestion', '')}")
        lines.append("")
        if r.get("revised_clause"):
            lines.append("**建议修改后的条款**：")
            lines.append("")
            lines.append("```text")
            lines.append(r["revised_clause"])
            lines.append("```")
            lines.append("")

    warnings = report.get("warnings") or []
    if warnings:
        lines.append("## 四、审查提示")
        lines.append("")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("> 本报告由 AI 辅助生成，仅作学习与参考，不构成正式法律意见；正式签署前请咨询专业律师。")
    return "\n".join(lines)


def show_risk_badge(level: str):
    color, text = RISK_BADGE.get(level, ("#5f6368", f"{level}风险"))
    st.markdown(
        f"<span style='background-color:{color};color:#fff;padding:2px 10px;"
        f"border-radius:4px;font-weight:600;font-size:13px'>{text}</span>",
        unsafe_allow_html=True,
    )



def render_agent_trace(trace):
    """展示 Agent 工具调用轨迹"""
    if not trace:
        return
    with st.expander("🔧 工具调用轨迹", expanded=True):
        call_no = 0
        for item in trace:
            if item.get("step") == "tool_call":
                call_no += 1
                st.markdown(
                    f"**{call_no}.** 🔧 调用 `{item.get('tool', '')}`，参数 `{item.get('args', {})}`"
                )
            else:
                st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;↳ 结果：{item.get('content', '')}")


# ---------- 会话状态 ----------
defaults = {
    "contract": None,          # 当前选中的合同信息
    "clauses": [],             # 当前合同的条款
    "report": None,            # 当前合同的审查报告
    "loaded_contract_id": None,
    "upload_nonce": 0,
    "pending_select": None,
    "pending_delete": None,
    "flash": None,
    "agent_messages": [],        # Agent 对话历史
    "agent_session_id": None,    # Agent 会话ID（多轮记忆）
    "agent_last_trace": [],      # 最近一次 Agent 工具调用轨迹
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

# 处理上一轮提交的删除操作（在渲染任何 widget 之前执行）
if st.session_state.pending_delete:
    target_id = st.session_state.pending_delete
    st.session_state.pending_delete = None
    result = api_delete(f"/api/contracts/{target_id}")
    if result and result.get("code") == 0:
        st.session_state.contract = None
        st.session_state.clauses = []
        st.session_state.report = None
        st.session_state.loaded_contract_id = None
        st.session_state.pop("selected_contract_id", None)
        st.session_state.flash = "🗑️ 合同已删除"
    else:
        st.session_state.flash = f"删除失败：{(result or {}).get('msg', '后端无响应')}"
    st.rerun()

# 处理上一轮上传成功后切换到新合同
if st.session_state.pending_select:
    st.session_state["selected_contract_id"] = st.session_state.pending_select
    st.session_state.pending_select = None

# ---------- 标题 ----------
st.title("📄 企业合同审查与风险提示助手")
st.caption(
    "上传合同 → 条款抽取 → 风险点识别 → 引用依据 → 修改建议 "
    "｜ FastAPI + LangChain + Chroma + 结构化输出 + Streamlit"
)
if st.session_state.flash:
    st.success(st.session_state.flash)
    st.session_state.flash = None

# ---------- 侧边栏 ----------
with st.sidebar:
    st.markdown("### 🔌 服务状态")
    health = api_get("/health", timeout=2)
    if health and health.get("code") == 0:
        st.success("后端服务正常")
    else:
        st.error("后端服务未启动（uvicorn app.main:app --port 8001）")

    reg_status = api_get("/api/regulations/status", timeout=5)
    if reg_status and reg_status.get("code") == 0:
        reg_data = reg_status.get("data") or {}
        st.caption(
            f"📚 依据库：{reg_data.get('document_count', 0)} 条依据 / "
            f"{reg_data.get('source_count', 0)} 个来源"
        )
        sources = reg_data.get("sources") or {}
        if sources:
            st.markdown("\n".join(f"- 《{name}》 {count} 条" for name, count in sources.items()))
    else:
        st.caption("依据库状态暂不可用（需配置 DEEPSEEK_API_KEY）")

    if st.button("重新加载依据库", icon=":material/refresh:", width="stretch"):
        with st.spinner("正在重新向量化依据库..."):
            result = api_post("/api/regulations/reload", timeout=300)
        if result and result.get("code") == 0:
            st.success(f"依据库已重建：{(result.get('data') or {}).get('loaded', 0)} 条")
            st.rerun()
        else:
            st.error(f"重建失败：{(result or {}).get('msg', '后端无响应')}")

    st.markdown("---")
    st.markdown("### ⚙️ 审查设置")
    top_k = st.slider("每条条款检索依据条数 top_k", min_value=1, max_value=6, value=3, step=1)
    temperature = st.slider(
        "temperature", min_value=0.0, max_value=1.0, value=float(config.DEFAULT_TEMPERATURE), step=0.1
    )

    st.markdown("---")
    st.markdown("### 📁 已上传合同")
    contracts_resp = api_get("/api/contracts", timeout=5)
    contracts = (contracts_resp or {}).get("data", {}).get("contracts", []) if contracts_resp else []

    if contracts:
        ids = [c["contract_id"] for c in contracts]
        labels = {
            c["contract_id"]: (
                f"{c['filename']}（{c.get('clause_count', 0)}条"
                f"{' · ' + c['overall_risk_level'] + '风险' if c.get('overall_risk_level') else ''}）"
            )
            for c in contracts
        }
        if st.session_state.get("selected_contract_id") not in ids:
            st.session_state["selected_contract_id"] = ids[0]
        st.selectbox(
            "选择合同",
            options=ids,
            format_func=lambda cid: labels.get(cid, cid),
            key="selected_contract_id",
        )
        selected_id = st.session_state.get("selected_contract_id")
        if selected_id and selected_id != st.session_state.loaded_contract_id:
            detail = api_get(f"/api/contracts/{selected_id}", timeout=10)
            if detail and detail.get("code") == 0:
                data = detail.get("data") or {}
                st.session_state.contract = data.get("contract")
                st.session_state.clauses = data.get("clauses") or []
                report_resp = api_get(f"/api/reviews/{selected_id}", timeout=10)
                st.session_state.report = (
                    report_resp.get("data")
                    if report_resp and report_resp.get("code") == 0
                    else None
                )
                st.session_state.loaded_contract_id = selected_id

        if st.button("删除当前合同", icon=":material/delete:", width="stretch"):
            st.session_state.pending_delete = selected_id
            st.rerun()
    else:
        st.caption("暂无已上传合同")

# ---------- 主区域：合同审查 / Agent 对话 ----------
tab_review, tab_agent = st.tabs(["📄 合同审查", "🤖 Agent 对话"])

with tab_review:
    # ---------- 上传区域 ----------
    with st.container(border=True):
        st.markdown("#### 📤 上传合同")
        st.caption("支持 PDF / DOCX / TXT / MD，单个文件不超过 10 MB；上传后自动解析并按条款切分入库（Chroma contracts 集合）")
        upload_col, button_col = st.columns([4, 1], vertical_alignment="bottom")
        with upload_col:
            uploaded_file = st.file_uploader(
                "选择合同文件",
                type=["txt", "md", "docx", "pdf"],
                key=f"uploader_{st.session_state.upload_nonce}",
                label_visibility="collapsed",
            )
        with button_col:
            upload_clicked = st.button(
                "上传并解析",
                type="primary",
                icon=":material/upload:",
                width="stretch",
                disabled=uploaded_file is None,
            )

        if upload_clicked and uploaded_file is not None:
            with st.spinner("正在解析合同并写入向量库..."):
                result = api_post(
                    "/api/contracts/upload",
                    timeout=120,
                    files={"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type or "application/octet-stream")},
                )
            if result and result.get("code") == 0:
                info = result.get("data") or {}
                st.session_state.pending_select = info.get("contract_id")
                st.session_state.upload_nonce += 1
                st.session_state.flash = (
                    f"✅ 合同上传成功：{info.get('filename')}（切分 {info.get('clause_count', 0)} 条条款）"
                )
                st.rerun()
            else:
                st.error(f"上传失败：{(result or {}).get('msg', '后端无响应')}")

    # ---------- 当前合同：审查与报告 ----------
    contract = st.session_state.contract
    clauses = st.session_state.clauses or []
    report = st.session_state.report

    if contract:
        st.markdown("---")
        info_col, action_col = st.columns([4, 1], vertical_alignment="center")
        with info_col:
            st.markdown(
                f"### 📄 当前合同：{contract.get('filename', '')} "
                f"<span style='color:#5f6368;font-size:14px'>（{contract.get('contract_id', '')} · "
                f"{contract.get('clause_count', 0)} 条条款 · 上传于 {contract.get('uploaded_at', '')}）</span>",
                unsafe_allow_html=True,
            )
            if contract.get("last_review_time"):
                st.caption(
                    f"最近审查：{contract.get('last_review_time')} ｜ 整体风险等级："
                    f"{contract.get('overall_risk_level') or '—'} ｜ 风险点：{contract.get('risk_count', 0)} 个"
                )
        with action_col:
            review_clicked = st.button(
                "🚀 开始智能审查",
                type="primary",
                width="stretch",
                disabled=(not clauses),
            )

        if review_clicked:
            with st.spinner("正在调用大模型进行条款抽取、依据检索与风险识别，请稍候（约 30~120 秒）..."):
                result = api_post(
                    "/api/review",
                    timeout=900,
                    json={
                        "contract_id": contract.get("contract_id"),
                        "top_k": top_k,
                        "temperature": temperature,
                    },
                )
            if result and result.get("code") == 0:
                st.session_state.report = result.get("data")
                st.session_state.flash = "✅ 合同审查完成"
                st.rerun()
            else:
                st.error(f"审查失败：{(result or {}).get('msg', '后端无响应')}")

        if report:
            # ---------- 审查概览 ----------
            counts = report.get("risk_counts") or {}
            metric_cols = st.columns(5)
            metric_cols[0].metric("整体风险等级", report.get("overall_risk_level", "—"))
            metric_cols[1].metric("🔴 高风险", counts.get("高", 0))
            metric_cols[2].metric("🟠 中风险", counts.get("中", 0))
            metric_cols[3].metric("🔵 低风险", counts.get("低", 0))
            metric_cols[4].metric("📋 条款数", len(report.get("clauses") or clauses))

            meta_bits = []
            if report.get("contract_type"):
                meta_bits.append(f"**合同类型**：{report['contract_type']}")
            if report.get("parties"):
                meta_bits.append(f"**合同当事人**：{'、'.join(report['parties'])}")
            if report.get("summary"):
                meta_bits.append(f"**合同概述**：{report['summary']}")
            meta_bits.append(
                f"**审查时间**：{report.get('created_at', '')} ｜ **模型**：{report.get('model', '')} ｜ "
                f"**依据库**：{report.get('knowledge_count', 0)} 条"
            )
            st.markdown("  \n".join(meta_bits))

            missing = report.get("missing_clauses") or []
            if missing:
                st.warning("⚠️ 未发现以下关键条款，建议补充：" + "、".join(missing))
            for warning in report.get("warnings") or []:
                st.info(f"ℹ️ {warning}")

            tab_clauses, tab_risks, tab_basis, tab_export = st.tabs(
                ["📋 条款抽取", "⚠️ 风险点与修改建议", "📚 引用依据汇总", "⬇️ 导出报告"]
            )

            # ---------- 条款抽取 ----------
            with tab_clauses:
                report_clauses = report.get("clauses") or clauses
                if report_clauses:
                    df = pd.DataFrame(
                        [
                            {
                                "条款号": c.get("clause_no", ""),
                                "类别": c.get("clause_type", ""),
                                "标题": c.get("title", ""),
                                "初筛风险": "⚠️" if c.get("risk_hint") else "",
                                "摘要": c.get("summary", ""),
                                "原文": c.get("text", ""),
                                "页码": c.get("page") if c.get("page") else "",
                            }
                            for c in report_clauses
                        ]
                    )
                    st.dataframe(
                        df,
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "原文": st.column_config.TextColumn("原文", width="large"),
                            "摘要": st.column_config.TextColumn("摘要", width="medium"),
                        },
                    )
                    st.caption(f"共 {len(report_clauses)} 条条款（结构化输出：条款分类 / 标题 / 摘要 / 初筛风险）")
                else:
                    st.info("暂无条款数据")

            # ---------- 风险点与修改建议 ----------
            with tab_risks:
                level_filter = st.multiselect(
                    "按风险等级筛选",
                    options=RISK_LEVELS,
                    default=RISK_LEVELS,
                    key="risk_level_filter",
                )
                risks = report.get("risks") or []
                shown = [r for r in risks if r.get("risk_level") in level_filter] if level_filter else []
                if not risks:
                    st.success("未发现风险点")
                elif not shown:
                    st.info("没有符合筛选条件的风险点")
                for r in shown:
                    title = (
                        f"{r.get('risk_id', '')}  [{r.get('risk_level', '')}风险]  "
                        f"{r.get('category', '')} · {r.get('clause_no', '')}"
                    )
                    with st.expander(title, expanded=(r.get("risk_level") == "高")):
                        show_risk_badge(r.get("risk_level", ""))
                        st.markdown(f"**风险说明**：{r.get('risk_description', '')}")
                        if r.get("clause_text"):
                            st.markdown("**对应条款原文**：")
                            st.code(r["clause_text"], language="text")
                        bases = r.get("legal_basis") or []
                        if bases:
                            st.markdown(f"**📚 引用依据（{len(bases)} 条）**：")
                            for i, b in enumerate(bases, 1):
                                sim = float(b.get("similarity", 0) or 0)
                                st.markdown(
                                    f"- **[{i}] 《{b.get('law_name', '')}》{b.get('article', '')}**"
                                    f"（来源：{b.get('source', '')}，相似度 {sim:.3f}）"
                                )
                                st.caption(b.get("excerpt", ""))
                        else:
                            st.markdown("**📚 引用依据**：未匹配到明确依据")
                        if r.get("legal_reasoning"):
                            st.markdown(f"**依据分析**：{r['legal_reasoning']}")
                        st.markdown(f"**✏️ 修改建议**：{r.get('suggestion', '')}")
                        if r.get("revised_clause"):
                            st.markdown("**建议修改后的条款**：")
                            st.code(r["revised_clause"], language="text")

            # ---------- 引用依据汇总 ----------
            with tab_basis:
                basis_map = {}
                for r in report.get("risks") or []:
                    for b in r.get("legal_basis") or []:
                        key = (b.get("law_name", ""), b.get("article", ""))
                        entry = basis_map.setdefault(
                            key,
                            {
                                "law_name": b.get("law_name", ""),
                                "article": b.get("article", ""),
                                "source": b.get("source", ""),
                                "excerpt": b.get("excerpt", ""),
                                "max_similarity": float(b.get("similarity", 0) or 0),
                                "risk_ids": [],
                            },
                        )
                        if r.get("risk_id") not in entry["risk_ids"]:
                            entry["risk_ids"].append(r.get("risk_id"))
                if basis_map:
                    st.caption(f"共引用 {len(basis_map)} 条不同的法规/审查规则依据（按引用到的依据去重）")
                    for b in sorted(basis_map.values(), key=lambda x: -x["max_similarity"]):
                        with st.expander(
                            f"《{b['law_name']}》{b['article']}  ·  被 {', '.join(b['risk_ids'])} 引用"
                            f"  ·  最高相似度 {b['max_similarity']:.3f}"
                        ):
                            st.markdown(f"**来源**：{b['source']}")
                            st.markdown(b["excerpt"])
                else:
                    st.info("暂无引用依据（可能是风险点均未匹配到依据库内容）")

            # ---------- 导出报告 ----------
            with tab_export:
                md_text = build_markdown_report(report)
                json_text = json.dumps(report, ensure_ascii=False, indent=2)
                stem = Path(report.get("filename") or "contract").stem
                col_md, col_json = st.columns(2)
                with col_md:
                    st.download_button(
                        "⬇️ 下载 Markdown 报告",
                        data=md_text,
                        file_name=f"审查报告_{stem}.md",
                        mime="text/markdown",
                        width="stretch",
                    )
                with col_json:
                    st.download_button(
                        "⬇️ 下载 JSON 报告",
                        data=json_text,
                        file_name=f"审查报告_{stem}.json",
                        mime="application/json",
                        width="stretch",
                    )
                st.markdown("#### 报告预览（Markdown）")
                st.code(md_text, language="markdown")
        else:
            # 尚无报告：仅展示条款
            st.info("尚未生成审查报告，点击右上角「🚀 开始智能审查」生成（条款抽取 + 风险点识别 + 引用依据 + 修改建议）")
            if clauses:
                df = pd.DataFrame(
                    [
                        {
                            "条款号": c.get("clause_no", ""),
                            "标题": c.get("title", ""),
                            "原文": c.get("text", ""),
                            "页码": c.get("page") if c.get("page") else "",
                        }
                        for c in clauses
                    ]
                )
                st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.info("👆 请先上传一份合同（或从左侧选择已上传的合同），查看条款抽取与审查结果")
        st.markdown(
            "**使用流程**：上传合同 → 自动解析切分条款并写入 Chroma → 点击「开始智能审查」→ "
            "查看条款抽取、风险点与修改建议、引用依据，并导出审查报告。"
        )

# ---------- Agent 对话页签 ----------
with tab_agent:
    st.markdown("#### 🤖 合同审查 Agent")
    st.caption(
        "Agent 会根据问题自主调用工具：查询合同 / 查看条款 / 检索法规依据 / 读取审查报告 / 执行审查 / 安全计算"
        "（同一会话支持多轮记忆）"
    )

    if st.session_state.agent_session_id is None:
        st.session_state.agent_session_id = uuid.uuid4().hex

    col_new, col_info = st.columns([1, 4], vertical_alignment="center")
    with col_new:
        if st.button("新建对话", icon=":material/add_comment:", width="stretch", key="agent_new_chat"):
            st.session_state.agent_session_id = uuid.uuid4().hex
            st.session_state.agent_messages = []
            st.session_state.agent_last_trace = []
            st.rerun()
    with col_info:
        current = st.session_state.contract or {}
        if current:
            st.caption(
                f"当前选中合同：{current.get('filename', '')}（ID：{current.get('contract_id', '')}）；"
                "也可直接说“审查当前合同”或指定合同ID/文件名。"
            )
        else:
            st.caption("尚未选择合同：可先上传合同，或直接问“有哪些已上传的合同？”")

    example_questions = [
        "现在有哪些已上传的合同？",
        "帮我查看当前选中合同的条款",
        "检索“违约金过高”相关的法规依据",
        "当前合同的审查结果里有哪些高风险点？",
    ]
    ex_cols = st.columns(2)
    for i, q in enumerate(example_questions):
        with ex_cols[i % 2]:
            if st.button(q, key=f"agent_ex_{i}", width="stretch"):
                st.session_state.agent_pending_prompt = q
                st.rerun()

    if st.session_state.agent_last_trace:
        st.markdown("**🔧 最近一次工具调用轨迹**")
        for item in st.session_state.agent_last_trace:
            if item.get("step") == "tool_call":
                st.markdown(
                    f"- 🔧 调用 `{item.get('tool', '')}`，参数 `{item.get('args', {})}`"
                )
            else:
                st.markdown(f"  - 结果：{item.get('content', '')}")

    st.markdown("---")

    for message in st.session_state.agent_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            render_agent_trace(message.get("trace") or [])

    agent_prompt = st.chat_input(
        "向合同审查 Agent 提问，例如：帮我审查当前合同的风险（明确要求才会触发完整审查）",
        submit_mode="disable",
        key="agent_chat_input",
    )
    if not agent_prompt:
        agent_prompt = st.session_state.pop("agent_pending_prompt", None)

    if agent_prompt:
        st.session_state.agent_messages.append({"role": "user", "content": agent_prompt})
        with st.chat_message("user"):
            st.markdown(agent_prompt)

        with st.chat_message("assistant"):
            with st.spinner("Agent 正在思考并调用工具（完整审查约需 30~180 秒）..."):
                result = api_post(
                    "/api/agent/chat",
                    timeout=900,
                    json={
                        "message": agent_prompt,
                        "session_id": st.session_state.agent_session_id,
                    },
                )
            if result and result.get("code") == 0:
                data = result.get("data") or {}
                reply = data.get("reply") or "（空响应）"
                trace = data.get("trace") or []
                st.session_state.agent_session_id = (
                    data.get("session_id") or st.session_state.agent_session_id
                )
                st.markdown(reply)
                render_agent_trace(trace)
            else:
                reply = f"Agent 调用失败：{(result or {}).get('msg', '后端无响应')}"
                trace = []
                st.error(reply)
            st.session_state.agent_messages.append(
                {"role": "assistant", "content": reply, "trace": trace}
            )
            st.session_state.agent_last_trace = trace

        # 若本轮 Agent 调用了 review_contract，刷新当前合同报告与合同列表状态
        reviewed_ids = [
            (t.get("args") or {}).get("contract_id")
            for t in trace
            if t.get("step") == "tool_call" and t.get("tool") == "review_contract"
        ]
        if reviewed_ids:
            selected = st.session_state.get("selected_contract_id")
            if selected in reviewed_ids:
                report_resp = api_get(f"/api/reviews/{selected}", timeout=10)
                if report_resp and report_resp.get("code") == 0:
                    st.session_state.report = report_resp.get("data")
            st.rerun()
