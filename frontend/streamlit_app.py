"""企业合同审查与风险提示助手 —— Streamlit 前端（克制型专业工作台风格）

启动方式：
1) 在项目根目录运行：streamlit run frontend\\streamlit_app.py（.streamlit/config.toml 已设置 8502 端口）
2) 指定端口：streamlit run frontend\\streamlit_app.py --server.port 8502

后端地址从 app/config.py 读取（默认 http://127.0.0.1:8001）
"""
import html
import json
import sys
import uuid
from pathlib import Path

import requests
import streamlit as st
import streamlit.components.v1 as components
from markdown_it import MarkdownIt

# 兼容从项目根目录或 frontend 目录启动
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import config

API_BASE = f"http://{config.HOST}:{config.PORT}"

# ---------- 页面配置 ----------
st.set_page_config(
    page_title="企业合同审查与风险提示助手",
    page_icon="§",
    layout="wide",
    initial_sidebar_state="expanded",
)

RISK_LEVELS = ["高", "中", "低"]
RISK_META = {
    "高": ("high", "高风险"),
    "中": ("mid", "中风险"),
    "低": ("low", "低风险"),
}

_MD = MarkdownIt("commonmark", {"breaks": True})


# ---------- 样式 ----------
CSS = """
<style>
:root {
  --surface: #F3F3F1;
  --surface-read: #FAFAF8;
  --surface-white: #FFFFFF;
  --ink: #1F2328;
  --ink-2: #4B5563;
  --muted: #6B7280;
  --muted-2: #858C94;
  --hairline: #E5E5E3;
  --hairline-strong: #D7D7D3;
  --brand: #2F4A7A;
  --brand-soft: #EDF1F7;
  --high: #A94743;
  --mid: #A9712A;
  --low: #4B7F65;
  --pass: #2F7A5B;
  --radius: 4px;
}

html, body, [class*="css"] {
  font-family: "Inter", "Source Sans 3", "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans SC", sans-serif;
  color: var(--ink);
}
[data-testid="stAppViewContainer"] {
  background: var(--surface);
  font-size: 15px;
  line-height: 1.45;
}
[data-testid="stHeader"] {
  background: transparent;
  pointer-events: none; /* 透明头部不拦截页面点击 */
}
[data-testid="stToolbar"] {
  display: flex !important;
  pointer-events: none;
  background: transparent;
}
[data-testid="stToolbarActions"],
[data-testid="stAppDeployButton"],
[data-testid="stMainMenu"],
#MainMenu, footer {
  display: none !important;
}
/* 侧边栏收起时保留展开按钮的可见尺寸与可点击区域 */
[data-testid="stExpandSidebarButton"] {
  display: inline-flex !important;
  pointer-events: auto !important;
  width: 28px;
  height: 28px;
  visibility: visible !important;
  opacity: 1 !important;
}
.block-container {
  padding-top: 1.1rem !important;
  padding-bottom: 2.6rem !important;
  max-width: 1700px;
}
section[data-testid="stSidebar"] {
  background: var(--surface);
  border-right: 1px solid var(--hairline);
}
section[data-testid="stSidebar"] > div {
  padding-top: 1.1rem;
}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
  gap: 0.6rem;
}

/* 文字层级 */
h1, h2, h3, h4, h5 {
  color: var(--ink) !important;
  font-weight: 600 !important;
  letter-spacing: 0 !important;
}
p, li {
  color: var(--ink);
}
.stMarkdown p {
  margin-bottom: 0.4rem;
}
code, pre, .mono {
  font-family: "Cascadia Mono", "SFMono-Regular", Consolas, "Liberation Mono", monospace;
  font-variant-numeric: tabular-nums;
}

/* 侧栏 */
.side-brand {
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--ink);
  padding: 2px 0 2px;
}
.side-sub {
  font-size: 12px;
  color: var(--muted-2);
  margin-top: 2px;
}
.side-section-label {
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--muted);
  margin: 4px 0 2px;
  text-transform: uppercase;
}
.side-user {
  font-size: 12.5px;
  color: var(--ink-2);
  background: var(--surface-read);
  border: 1px solid var(--hairline);
  border-radius: var(--radius);
  padding: 6px 10px;
  margin: 6px 0 4px;
}
.side-user b { color: var(--ink); font-weight: 600; }
/* 侧边栏页面导航（位于品牌 / 当前账号下方，st.page_link 渲染） */
.st-key-side_page_nav {
  gap: 2px !important;
}
/* 取消 stPageLink 外层元素的负外边距（默认 -6px 补偿只适用于 28px 默认链接高度），避免悬停高亮与相邻项重叠 */
.st-key-side_page_nav > .stElementContainer {
  margin: 0 !important;
}
.st-key-side_page_nav [data-testid="stPageLink"] a {
  color: var(--ink-2) !important;
  font-size: 13.5px;
  font-weight: 500;
  padding: 5px 10px !important;
  border-radius: var(--radius);
  text-decoration: none !important;
}
.st-key-side_page_nav [data-testid="stPageLink"] a:hover {
  background: rgba(47, 74, 122, 0.08) !important;
  color: var(--ink) !important;
}
.st-key-side_page_nav [data-testid="stPageLink"] a p {
  font-size: 13.5px;
  font-weight: inherit;
  color: inherit;
}
.st-key-auth_box {
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius);
  padding: 22px 24px 16px;
  margin-top: 36px;
}
.auth-title {
  font-size: 20px;
  font-weight: 600;
  color: var(--ink);
  letter-spacing: 0.01em;
}
.auth-sub {
  font-size: 13px;
  color: var(--muted);
  margin: 4px 0 10px;
}
.auth-hint {
  font-size: 12px;
  color: var(--muted-2);
  margin-top: 8px;
  line-height: 1.6;
}
.hairline {
  height: 1px;
  background: var(--hairline);
  margin: 10px 0 6px;
}
.status-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ink-2);
  padding: 2px 0;
}
.dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--muted-2);
  flex: 0 0 auto;
}
.dot-pass { background: var(--pass); }
.dot-high { background: var(--high); }
.dot-mid { background: var(--mid); }
.dot-low { background: var(--low); }
.dot-brand { background: var(--brand); }
.dot-error { background: var(--high); }
.reg-box {
  border-top: 1px solid var(--hairline);
  border-bottom: 1px solid var(--hairline);
  padding: 8px 0;
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.55;
}
.reg-box b {
  color: var(--ink-2);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.reg-list {
  margin-top: 4px;
  color: var(--muted);
  font-size: 12px;
}
.reg-list span {
  display: inline-block;
  margin-right: 8px;
}

/* 通知 */
.notice {
  font-size: 13.5px;
  color: var(--ink-2);
  background: var(--surface-white);
  border: 1px solid var(--hairline);
  border-left: 3px solid var(--brand);
  border-radius: 2px;
  padding: 9px 12px;
  margin: 6px 0 10px;
}
.notice-error {
  border-left-color: var(--high);
  color: #6E2B28;
}
.notice-warn {
  border-left-color: var(--mid);
  color: #6B4A1E;
}

/* 按钮：安静，唯一主按钮为实心 */
.stButton > button,
.stDownloadButton > button,
button[kind="secondary"],
[data-testid="stBaseButton-secondary"] {
  background: transparent !important;
  color: var(--ink) !important;
  border: 1px solid var(--hairline-strong) !important;
  border-radius: var(--radius) !important;
  font-size: 13.5px !important;
  font-weight: 500 !important;
  min-height: 36px;
  box-shadow: none !important;
  transition: background-color 180ms ease, border-color 180ms ease, color 180ms ease;
}
.stButton > button:hover,
.stDownloadButton > button:hover,
button[kind="secondary"]:hover,
[data-testid="stBaseButton-secondary"]:hover {
  background: #ECECE9 !important;
  border-color: #C6C6C1 !important;
  color: var(--ink) !important;
}
.stButton > button[kind="primary"],
button[kind="primary"],
button[data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primary"] {
  background: var(--brand) !important;
  color: #FFFFFF !important;
  border: 1px solid var(--brand) !important;
  font-weight: 600 !important;
}
.stButton > button[kind="primary"] p,
button[kind="primary"] p,
button[data-testid="stBaseButton-primary"] p,
[data-testid="stBaseButton-primary"] p {
  color: #FFFFFF !important;
}
.stButton > button[kind="primary"]:hover,
button[kind="primary"]:hover,
button[data-testid="stBaseButton-primary"]:hover,
[data-testid="stBaseButton-primary"]:hover {
  background: #263E66 !important;
  border-color: #263E66 !important;
  color: #FFFFFF !important;
}
.stButton > button:disabled,
.stDownloadButton > button:disabled {
  opacity: 0.45 !important;
}

/* 表单控件 */
[data-testid="stSidebar"] .stSelectbox label,
[data-testid="stSidebar"] .stSlider label,
[data-testid="stSidebar"] .stFileUploader label {
  font-size: 12.5px !important;
  color: var(--muted) !important;
}
[data-baseweb="select"] > div,
[data-baseweb="base-input"] {
  background: var(--surface-white) !important;
  border-color: var(--hairline) !important;
  border-radius: 3px !important;
  font-size: 13px !important;
  min-height: 36px;
}
[data-testid="stFileUploader"] section {
  background: var(--surface-white) !important;
  border: 1px dashed var(--hairline-strong) !important;
  border-radius: 3px !important;
  padding: 10px 12px !important;
  min-height: 0 !important;
}
[data-testid="stFileUploader"] section [data-testid="stFileUploaderDropzone"] {
  background: transparent !important;
  border: none !important;
  padding: 0 !important;
  min-height: 0 !important;
}
[data-testid="stFileUploader"] small,
[data-testid="stFileUploaderDropzoneInstructions"] {
  display: none !important;
}
[data-testid="stFileUploaderDropzone"] > span {
  display: block !important;
  width: 100% !important;
}
[data-testid="stFileUploader"] button {
  width: 100% !important;
  background: transparent !important;
  color: var(--ink-2) !important;
  border: 1px solid var(--hairline-strong) !important;
  border-radius: 3px !important;
  min-height: 34px !important;
  font-size: 12.5px !important;
  box-shadow: none !important;
  justify-content: center !important;
}
[data-testid="stFileUploader"] button p {
  font-size: 0 !important;
}
[data-testid="stFileUploader"] button p::after {
  content: "选择文件";
  font-size: 12.5px;
  color: var(--ink-2);
}
[data-testid="stFileUploader"] button:hover {
  background: #ECECE9 !important;
  border-color: #C6C6C1 !important;
}
[data-testid="stSlider"] [data-testid="stThumbValue"] {
  font-size: 12px;
  color: var(--muted);
}
.stSlider [role="slider"] {
  background: var(--brand) !important;
}
.stSlider [data-baseweb="slider"] div[data-testid="stSliderTickBarMin"],
.stSlider [data-baseweb="slider"] div[data-testid="stSliderTickBarMax"] {
  color: var(--muted-2);
}
[data-testid="stMultiSelect"] label {
  font-size: 12.5px !important;
  color: var(--muted) !important;
}
[data-testid="stMultiSelect"] [data-baseweb="select"] > div {
  background: var(--surface-read) !important;
  border-color: var(--hairline) !important;
  min-height: 34px;
}
[data-testid="stMultiSelect"] [data-baseweb="tag"] {
  background: var(--brand-soft) !important;
  color: var(--brand) !important;
  border-radius: 2px !important;
  font-size: 12px !important;
}

/* 顶部 Tab */
.stTabs [data-baseweb="tab-list"] {
  gap: 26px;
  background: transparent;
  border-bottom: 1px solid var(--hairline);
  padding-bottom: 0;
}
.stTabs [data-baseweb="tab"] {
  height: auto;
  padding: 8px 0 10px;
  background: transparent;
  color: var(--muted);
  font-size: 14.5px;
  font-weight: 500;
  border-radius: 0;
}
.stTabs [aria-selected="true"] {
  color: var(--brand) !important;
  font-weight: 600;
}
.stTabs [data-baseweb="tab-highlight"] {
  background: var(--brand);
  height: 2px;
}
.stTabs [data-baseweb="tab-border"] {
  display: none;
}
.stTabs [data-baseweb="tab-panel"] {
  padding-top: 14px;
}

/* 顶栏 */
.topbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 28px;
  padding: 2px 0 14px;
  border-bottom: 1px solid var(--hairline);
  margin-bottom: 14px;
}
.topbar-left { min-width: 0; }
.topbar-kicker {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.09em;
  color: var(--muted-2);
  margin-bottom: 5px;
}
.doc-title {
  font-size: 23px;
  line-height: 1.28;
  font-weight: 600;
  color: var(--ink);
  margin: 0 0 6px;
  overflow-wrap: anywhere;
}
.doc-meta {
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.5;
  font-variant-numeric: tabular-nums;
}
.doc-meta .sep { color: #C4C4BF; padding: 0 5px; }
.overall-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--ink-2);
  font-weight: 500;
}
.kpi-row {
  display: flex;
  align-items: stretch;
  gap: 0;
  flex: 0 0 auto;
}
.kpi {
  min-width: 92px;
  padding: 0 20px;
  border-left: 1px solid var(--hairline);
  text-align: left;
}
.kpi:first-child { border-left: none; }
.kpi-num {
  font-size: 34px;
  line-height: 1.05;
  font-weight: 600;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.01em;
}
.kpi-num.kpi-high { color: var(--high); }
.kpi-label {
  margin-top: 5px;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.3;
}

/* 阅读区 */
.reader {
  background: var(--surface-read);
  border: 1px solid var(--hairline);
  border-radius: var(--radius);
  overflow: clip;
}
.reader-head {
  position: sticky;
  top: 0;
  z-index: 20;
  background: var(--surface-read);
  border-bottom: 1px solid var(--hairline);
  padding: 13px 26px 9px;
}
/* 双栏独立小页面：固定头部 + 下方内容区独立滚动 */
.st-key-workbench_topbar {
  position: sticky;
  top: 3.75rem;
  z-index: 45;
  background: var(--surface);
  padding-bottom: 6px;
}
.st-key-reader_panel,
.st-key-findings_panel {
  border: 1px solid var(--hairline);
  border-radius: var(--radius);
  background: var(--surface-read);
  padding-top: 0 !important;
  display: flex !important;
  flex-direction: column;
  overflow: hidden !important;
}
.st-key-findings_panel {
  background: var(--surface);
}
/* 左侧：合同原文标题与条款导航固定，条款正文在下方独立滚动 */
.st-key-reader_panel > [data-testid="stElementContainer"],
.st-key-reader_panel [data-testid="stMarkdown"],
.st-key-reader_panel [data-testid="stMarkdown"] > div,
.st-key-reader_panel [data-testid="stMarkdownContainer"] {
  flex: 1 1 0%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  margin: 0 !important;
  padding: 0 !important;
}
.st-key-reader_panel [data-testid="stMarkdown"] .reader {
  border: none;
  border-radius: 0;
  flex: 1 1 0%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.st-key-reader_panel .reader-head {
  flex: 0 0 auto;
  position: static;
  z-index: 5;
}
.st-key-reader_panel .reader-body {
  flex: 1 1 0%;
  min-height: 0;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}
/* 右侧：审查发现工具栏（含高/中/低统计）固定，风险列表在下方独立滚动 */
.st-key-findings_panel > [data-testid="stElementContainer"] {
  flex: 0 0 auto;
}
.st-key-findings_panel > [data-testid="stTabs"] {
  flex: 1 1 0%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.st-key-findings_panel [data-testid="stTabs"] > div:not([data-testid="stTabPanel"]) {
  flex: 1 1 0%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.st-key-findings_panel [data-testid="stTabs"] > div > div:first-child {
  flex: 0 0 auto;
}
.st-key-findings_panel [data-testid="stTabPanel"] {
  flex: 1 1 0%;
  min-height: 0;
  overflow: hidden;
}
.st-key-findings_panel [data-testid="stTabPanel"] > [data-testid="stVerticalBlock"] {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.st-key-findings_panel [data-testid="stTabPanel"] > [data-testid="stVerticalBlock"]:not(:has(.st-key-findings_toolbar)) {
  overflow-y: auto;
}
.pane-title-row {
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
}
.pane-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
  letter-spacing: 0.01em;
}
.pane-count {
  font-size: 12.5px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.pane-note {
  font-size: 12px;
  color: var(--muted-2);
  margin-left: auto;
}
.clause-nav {
  display: flex;
  gap: 6px;
  overflow-x: auto;
  padding-top: 8px;
  scrollbar-width: thin;
}
.clause-nav a {
  flex: 0 0 auto;
  font-size: 11.5px;
  line-height: 1.3;
  color: var(--muted);
  text-decoration: none !important;
  border: 1px solid var(--hairline);
  border-radius: 2px;
  padding: 2px 7px;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  transition: color 150ms ease, border-color 150ms ease;
}
.clause-nav a:hover {
  color: var(--brand);
  border-color: var(--brand);
}
.reader-body {
  padding: 8px 32px 34px;
}
.clause {
  padding: 22px 0 24px;
  border-bottom: 1px solid var(--hairline);
  scroll-margin-top: 12px; /* 正文区顶部留白 */
  max-width: 760px;
}
.clause:last-child { border-bottom: none; }
.clause-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 10px;
}
.clause-head-main {
  display: flex;
  align-items: baseline;
  gap: 9px;
  min-width: 0;
}
.clause-no {
  font-family: "Cascadia Mono", Consolas, monospace;
  font-size: 12px;
  font-weight: 600;
  color: var(--brand);
  letter-spacing: 0.01em;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.clause-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
  line-height: 1.35;
}
.clause-tags {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  justify-content: flex-end;
  flex: 0 0 auto;
}
.clause-type {
  font-size: 11.5px;
  color: var(--muted);
  border: 1px solid var(--hairline);
  border-radius: 2px;
  padding: 1px 6px;
  white-space: nowrap;
}
.clause-hint {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11.5px;
  color: var(--mid);
  white-space: nowrap;
}
.clause-page {
  font-size: 11.5px;
  color: var(--muted-2);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.clause-text {
  font-size: 15.5px;
  line-height: 1.68;
  color: var(--ink);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

/* 右侧发现面板 */
.findings-pane {
  background: var(--surface);
}
.findings-header {
  padding: 2px 0 6px;
}
.risk-summary {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-top: 7px;
  font-size: 12.5px;
  color: var(--ink-2);
  font-variant-numeric: tabular-nums;
}
.legend {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.st-key-findings_toolbar {
  background: var(--surface) !important;
  padding-top: 2px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--hairline);
  margin-bottom: 12px;
}
.st-key-findings_panel [data-testid="stTabPanel"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(.st-key-findings_toolbar) {
  flex: 0 0 auto !important;
  position: static !important;
  z-index: 5 !important;
  background: var(--surface) !important;
}
.st-key-findings_panel [data-testid="stTabPanel"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(.st-key-findings_toolbar) + [data-testid="stElementContainer"] {
  flex: 1 1 0%;
  min-height: 0;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}
.risk-list {
  margin-top: 2px;
}
.risk-item {
  --risk: var(--muted);
  border-left: 3px solid var(--risk);
  border-bottom: 1px solid var(--hairline);
  background: transparent;
  border-radius: 0;
}
.risk-item:first-child {
  border-top: 1px solid var(--hairline);
}
.risk-item.risk-high { --risk: var(--high); }
.risk-item.risk-mid { --risk: var(--mid); }
.risk-item.risk-low { --risk: var(--low); }
.risk-item summary {
  list-style: none;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 11px 10px 11px 13px;
  min-height: 44px;
  transition: background-color 150ms ease;
}
.risk-item summary::-webkit-details-marker { display: none; }
.risk-item summary:hover { background: #ECECE9; }
.risk-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--risk);
  flex: 0 0 auto;
}
.risk-id {
  font-family: "Cascadia Mono", Consolas, monospace;
  font-size: 11.5px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  flex: 0 0 auto;
}
.risk-key {
  font-size: 13.5px;
  font-weight: 500;
  color: var(--ink);
  line-height: 1.35;
  min-width: 0;
  flex: 1;
  overflow-wrap: anywhere;
}
.risk-level {
  font-size: 11.5px;
  color: var(--risk);
  font-weight: 600;
  white-space: nowrap;
  flex: 0 0 auto;
}
.risk-chevron {
  width: 6px;
  height: 6px;
  border-right: 1px solid var(--muted-2);
  border-bottom: 1px solid var(--muted-2);
  transform: rotate(-45deg);
  transition: transform 150ms ease;
  flex: 0 0 auto;
  margin-left: 2px;
}
.risk-item[open] .risk-chevron { transform: rotate(45deg); }
.risk-body {
  padding: 2px 16px 18px 13px;
  border-top: 1px solid var(--hairline);
}
.field-label {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: var(--muted-2);
  margin: 14px 0 5px;
}
.risk-desc, .field-text {
  font-size: 13.5px;
  line-height: 1.7;
  color: var(--ink);
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.clause-quote {
  margin-top: 12px;
  background: var(--surface-read);
  border: 1px solid var(--hairline);
  border-radius: 2px;
  padding: 10px 12px 12px;
}
.clause-quote .field-label { margin-top: 0; }
.quote-text {
  font-size: 13px;
  line-height: 1.65;
  color: var(--ink-2);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.basis-item {
  border-top: 1px solid var(--hairline);
  padding: 9px 0 2px;
}
.basis-item:first-child { border-top: none; padding-top: 2px; }
.basis-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
  line-height: 1.45;
}
.basis-meta {
  font-size: 11.5px;
  color: var(--muted-2);
  margin: 2px 0 4px;
  line-height: 1.45;
  font-variant-numeric: tabular-nums;
}
.basis-excerpt {
  font-size: 12.5px;
  line-height: 1.62;
  color: var(--ink-2);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.ai-block {
  margin-top: 14px;
  background: #EFEFEC;
  border-left: 3px solid var(--brand);
  padding: 10px 13px 12px;
}
.ai-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 5px;
}
.ai-label {
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.05em;
  color: var(--brand);
}
.ai-note {
  font-size: 11.5px;
  color: var(--muted-2);
}
.ai-text {
  font-size: 13.5px;
  line-height: 1.7;
  color: var(--ink);
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.revised-clause {
  margin-top: 10px;
  background: var(--surface-white);
  border: 1px solid var(--hairline);
  border-radius: 2px;
  padding: 9px 11px 10px;
}
.revised-clause .field-label { margin-top: 0; }
.revised-text {
  font-size: 13px;
  line-height: 1.65;
  color: var(--ink);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

/* 空状态 / 提示 */
.empty-state {
  background: var(--surface-read);
  border: 1px solid var(--hairline);
  border-radius: var(--radius);
  padding: 30px 32px;
  color: var(--ink-2);
  font-size: 14px;
  line-height: 1.75;
}
.empty-state .empty-title {
  font-size: 17px;
  font-weight: 600;
  color: var(--ink);
  margin-bottom: 6px;
}
.steps {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--hairline);
  color: var(--muted);
  font-size: 13px;
}

/* 依据汇总 / 导出 / 预览 */
.summary-note {
  font-size: 12.5px;
  color: var(--muted);
  margin-bottom: 8px;
}
.basis-row {
  border-top: 1px solid var(--hairline);
  border-bottom: 1px solid var(--hairline);
  margin-top: -1px;
  background: transparent;
}
.basis-row summary {
  list-style: none;
  cursor: pointer;
  padding: 10px 4px;
  font-size: 13.5px;
  color: var(--ink);
  display: flex;
  gap: 10px;
  align-items: baseline;
  transition: background-color 150ms ease;
}
.basis-row summary::-webkit-details-marker { display: none; }
.basis-row summary:hover { background: #ECECE9; }
.basis-row .basis-short {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.basis-row .basis-sim {
  font-size: 11.5px;
  color: var(--muted-2);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.basis-row .basis-body {
  padding: 2px 4px 14px;
  font-size: 13px;
  line-height: 1.68;
  color: var(--ink-2);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.preview-panel {
  margin-top: 14px;
  border-top: 1px solid var(--hairline);
  padding-top: 10px;
}
.preview-panel summary {
  cursor: pointer;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--ink);
  list-style: none;
}
.preview-panel summary::-webkit-details-marker { display: none; }
.md-preview {
  margin-top: 10px;
  padding: 14px 16px;
  background: var(--surface-read);
  border: 1px solid var(--hairline);
  border-radius: 2px;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--ink-2);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  max-height: 420px;
  overflow-y: auto;
  font-family: "Cascadia Mono", Consolas, monospace;
}

/* Agent 对话 */
.agent-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--hairline);
}
.agent-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--ink);
  margin-bottom: 3px;
}
.agent-sub {
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.55;
}
/* 法律咨询：律师卡片网格（每行 4 个） */
.consult-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-top: 16px;
}
.lawyer-card {
  background: var(--surface-white);
  border: 1px solid var(--hairline);
  border-radius: var(--radius);
  padding: 22px 16px 18px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  text-align: center;
}
.lawyer-avatar {
  width: 64px;
  height: 64px;
  border-radius: 50%;
  background: var(--surface-read);
  border: 1px solid var(--hairline-strong);
  color: var(--hairline-strong);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 6px;
  overflow: hidden;
}
.lawyer-avatar svg {
  width: 34px;
  height: 34px;
  display: block;
}
.lawyer-name {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
  line-height: 1.4;
}
.lawyer-phone {
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.5;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
}
@media (max-width: 900px) {
  .consult-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
/* Agent 页面侧边栏：我的对话列表 */
.st-key-agent_sessions_box button {
  justify-content: flex-start !important;
  text-align: left;
}
.st-key-agent_sessions_box button p {
  width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: left !important;
}
/* 删除会话按钮：压缩内边距，保证 ✕ 可见 */
[class*="st-key-agent_session_del_"] button {
  padding: 4px 0 !important;
  min-width: 30px;
  justify-content: center !important;
}
[class*="st-key-agent_session_del_"] button p {
  width: auto;
  text-align: center;
}
[class*="st-key-agent_session_del_"] button:hover {
  color: #B42318;
  border-color: #B42318;
}
/* Agent 页面：示例问题紧凑小按钮 */
.st-key-agent_examples button {
  padding: 4px 8px;
  min-height: 32px;
}
.st-key-agent_examples button p {
  font-size: 12px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.examples-label {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: var(--muted-2);
  margin: 4px 0 2px;
}
.msg {
  padding: 16px 0 17px;
  border-bottom: 1px solid var(--hairline);
}
.msg-role {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: var(--muted-2);
  margin-bottom: 6px;
}
.msg-assistant .msg-role { color: var(--brand); }
.msg-body {
  font-size: 14.5px;
  line-height: 1.7;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.msg-body p { margin: 0 0 0.55rem; }
.msg-body ol, .msg-body ul { margin: 0.2rem 0 0.6rem 1.2rem; padding: 0; }
.msg-body li { margin-bottom: 0.2rem; }
.msg-body strong { font-weight: 600; }
.msg-body code {
  background: #ECECE9;
  padding: 1px 4px;
  border-radius: 2px;
  font-size: 12.5px;
}
.msg-user .msg-body {
  white-space: pre-wrap;
}
.trace-box {
  margin-top: 10px;
  border: 1px solid var(--hairline);
  border-left: 3px solid var(--hairline-strong);
  background: var(--surface-read);
  border-radius: 2px;
  padding: 0;
}
.trace-box summary {
  cursor: pointer;
  list-style: none;
  padding: 8px 11px;
  font-size: 12px;
  color: var(--muted);
  font-weight: 500;
}
.trace-box summary::-webkit-details-marker { display: none; }
.trace-body {
  border-top: 1px solid var(--hairline);
  padding: 8px 11px 10px;
}
.trace-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 12px;
  line-height: 1.55;
  padding: 3px 0;
}
.trace-idx {
  color: var(--muted-2);
  font-variant-numeric: tabular-nums;
  min-width: 14px;
}
.trace-row code {
  color: var(--brand);
  background: var(--brand-soft);
  padding: 1px 5px;
  border-radius: 2px;
  font-size: 11.5px;
  white-space: nowrap;
}
.trace-args {
  color: var(--muted);
  font-size: 11.5px;
  overflow-wrap: anywhere;
}
.trace-result {
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--muted);
  padding: 2px 0 5px 22px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  border-bottom: 1px solid var(--hairline);
}
.trace-result:last-child { border-bottom: none; }

/* 聊天输入 */
[data-testid="stBottom"] {
  background: var(--surface);
  border-top: 1px solid var(--hairline);
}
[data-testid="stChatInput"] {
  background: var(--surface-white);
  border: 1px solid var(--hairline-strong);
  border-radius: 3px;
}
[data-testid="stChatInput"] textarea {
  font-size: 14px;
  color: var(--ink);
}
[data-testid="stChatInput"] button {
  color: var(--brand);
}

/* 响应式：窄屏单栏 */
@media (max-width: 1100px) {
  .topbar { flex-direction: column; align-items: flex-start; gap: 12px; }
  .kpi-row { border-top: 1px solid var(--hairline); padding-top: 10px; width: 100%; }
  .kpi { padding: 0 16px 0 0; margin-right: 16px; min-width: 0; border-left: none; border-right: 1px solid var(--hairline); }
  .kpi:last-child { border-right: none; }
  .reader-body { padding: 6px 20px 26px; }
  .reader-head { padding: 12px 20px 8px; }
}
</style>
"""

st.markdown(CSS, unsafe_allow_html=True)


# ---------- API 封装 ----------
def auth_headers() -> dict:
    token = st.session_state.get("auth_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def api_get(path: str, timeout: int = 5):
    try:
        resp = requests.get(f"{API_BASE}{path}", timeout=timeout, headers=auth_headers())
        return resp.json()
    except Exception:
        return None


def api_post(path: str, timeout: int = 120, **kwargs):
    try:
        headers = dict(kwargs.pop("headers", None) or {})
        headers.update(auth_headers())
        resp = requests.post(f"{API_BASE}{path}", timeout=timeout, headers=headers, **kwargs)
        try:
            return resp.json()
        except Exception:
            return {"code": resp.status_code, "msg": f"HTTP {resp.status_code}", "data": None}
    except Exception as e:
        return {"code": -1, "msg": f"请求失败: {e}", "data": None}


def api_delete(path: str, timeout: int = 60):
    try:
        resp = requests.delete(f"{API_BASE}{path}", timeout=timeout, headers=auth_headers())
        return resp.json()
    except Exception as e:
        return {"code": -1, "msg": f"请求失败: {e}", "data": None}


# ---------- 渲染辅助 ----------
def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def esc_br(value) -> str:
    return esc(value).replace("\n", "<br>")


def risk_cls(level: str) -> str:
    return {"高": "high", "中": "mid", "低": "low"}.get(level, "neutral")


def notice_html(text: str, kind: str = "info") -> str:
    return f'<div class="notice notice-{kind}">{esc_br(text)}</div>'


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


def inject_clause_nav_js() -> None:
    """让条款导航在左侧合同正文滚动容器内平滑跳转。"""
    components.html(
        """
<script>
(function () {
  const DOC = window.parent.document;
  if (DOC.__clauseNavBound) return;
  DOC.__clauseNavBound = true;

  function getScrollContainer() {
    const panel = DOC.querySelector('.st-key-reader_panel');
    if (panel) {
      const nodes = [panel, ...Array.from(panel.querySelectorAll('*'))];
      for (const el of nodes) {
        const st = window.parent.getComputedStyle(el);
        const oy = st.overflowY;
        if ((oy === 'auto' || oy === 'scroll' || oy === 'overlay') && el.scrollHeight > el.clientHeight + 20) {
          return el;
        }
      }
      return panel;
    }
    return DOC.querySelector('[data-testid="stMain"]') || DOC.scrollingElement || DOC.documentElement;
  }

  function scrollToClause(id, behavior) {
    if (!id) return false;
    const container = getScrollContainer();
    const target = DOC.getElementById(id);
    if (!container || !target) return false;
    const cRect = container.getBoundingClientRect();
    const tRect = target.getBoundingClientRect();
    const offset = 12; // 正文区在固定头部下方，仅留少量顶部空白
    const top = container.scrollTop + (tRect.top - cRect.top) - offset;
    container.scrollTo({ top: Math.max(0, top), behavior: behavior || "smooth" });
    return true;
  }

  DOC.addEventListener("click", function (e) {
    const link = e.target && e.target.closest ? e.target.closest(".clause-nav-link[data-clause-target]") : null;
    if (!link) return;
    const id = link.getAttribute("data-clause-target");
    if (!id) return;
    e.preventDefault();
    if (scrollToClause(id, "smooth")) {
      try { window.parent.history.replaceState(null, "", "#" + id); } catch (err) {}
    }
  }, true);

  function scrollFromHash() {
    const hash = (window.parent.location.hash || "").replace(/^#/, "");
    if (!hash) return;
    scrollToClause(hash, "auto");
  }

  window.parent.addEventListener("load", scrollFromHash);
  setTimeout(scrollFromHash, 60);
})();
</script>
        """,
        height=0,
    )


def render_topbar(contract: dict, clauses: list, report: dict | None) -> str:
    filename = contract.get("filename") or "未命名合同"
    cid = contract.get("contract_id") or ""
    uploaded = contract.get("uploaded_at") or "—"
    reviewed = (report or {}).get("created_at") or contract.get("last_review_time") or "尚未审查"
    report_clauses = (report or {}).get("clauses") or clauses or []
    total_clauses = len(report_clauses) or contract.get("clause_count", 0)
    counts = (report or {}).get("risk_counts") or {}
    high = counts.get("高", 0) if report else None
    missing = (report or {}).get("missing_clauses") or []
    warnings = (report or {}).get("warnings") or []
    pending = len(missing) + len(warnings) if report else None
    overall = (report or {}).get("overall_risk_level") or contract.get("overall_risk_level") or ""
    overall_cls = risk_cls(overall) if overall else "brand"

    meta_bits = [f"合同 ID {esc(cid)}", f"上传 {esc(uploaded)}", f"最近审查 {esc(reviewed)}"]
    meta_html = '<span class="sep">·</span>'.join(meta_bits)
    overall_html = ""
    if overall:
        overall_html = (
            f'<span class="sep">·</span><span class="overall-chip">'
            f'<span class="dot dot-{overall_cls}"></span>整体风险 {esc(overall)}</span>'
        )

    high_text = str(high) if high is not None else "—"
    pending_text = str(pending) if pending is not None else "—"
    return (
        '<div class="topbar">'
        '<div class="topbar-left">'
        '<div class="topbar-kicker">合同文件 · 审查工作台</div>'
        f'<div class="doc-title">{esc(filename)}</div>'
        f'<div class="doc-meta">{meta_html}{overall_html}</div>'
        '</div>'
        '<div class="kpi-row">'
        f'<div class="kpi"><div class="kpi-num">{esc(total_clauses)}</div><div class="kpi-label">条款总数</div></div>'
        f'<div class="kpi"><div class="kpi-num{" kpi-high" if high else ""}">{esc(high_text)}</div><div class="kpi-label">高风险</div></div>'
        f'<div class="kpi"><div class="kpi-num">{esc(pending_text)}</div><div class="kpi-label">待确认项</div></div>'
        '</div>'
        '</div>'
    )


def render_reader(contract: dict, clauses: list, report: dict | None) -> str:
    report_clauses = (report or {}).get("clauses") or []
    items = report_clauses or clauses or []
    if not items:
        return (
            '<div class="reader"><div class="reader-body">'
            '<div class="empty-state"><div class="empty-title">暂无条款</div>'
            '当前合同还没有可展示的条款，请重新上传或稍后重试。</div></div></div>'
        )

    nav_links = []
    parts = []
    for i, c in enumerate(items):
        cid_attr = f"clause-{i}"
        no = c.get("clause_no") or f"条款 {i + 1}"
        title = c.get("title") or ""
        ctype = c.get("clause_type") or ""
        hint = bool(c.get("risk_hint"))
        page = c.get("page")
        text = c.get("text") or ""

        nav_links.append(
            f'<a href="#{cid_attr}" data-clause-target="{cid_attr}" class="clause-nav-link">{esc(no)}</a>'
        )

        tags = []
        if ctype:
            tags.append(f'<span class="clause-type">{esc(ctype)}</span>')
        if hint:
            tags.append('<span class="clause-hint"><span class="dot dot-mid"></span>初筛关注</span>')
        if page:
            tags.append(f'<span class="clause-page">第 {esc(page)} 页</span>')
        title_html = f'<span class="clause-title">{esc(title)}</span>' if title else ''
        parts.append(
            f'<article class="clause" id="{cid_attr}">'
            '<header class="clause-head">'
            f'<div class="clause-head-main"><span class="clause-no">{esc(no)}</span>{title_html}</div>'
            f'<div class="clause-tags">{"".join(tags)}</div>'
            '</header>'
            f'<div class="clause-text">{esc_br(text)}</div>'
            '</article>'
        )

    return (
        '<div class="reader">'
        '<div class="reader-head">'
        '<div class="pane-title-row">'
        '<span class="pane-title">合同原文</span>'
        f'<span class="pane-count">{len(items)} 条条款</span>'
        '<span class="pane-note">保留原始文本</span>'
        '</div>'
        f'<nav class="clause-nav" aria-label="条款导航">{"".join(nav_links)}</nav>'
        '</div>'
        f'<div class="reader-body">{"".join(parts)}</div>'
        '</div>'
    )


def render_findings_header(report: dict | None, shown: int, total: int) -> str:
    counts = (report or {}).get("risk_counts") or {}
    if not report:
        return (
            '<div class="findings-header"><div class="pane-title-row">'
            '<span class="pane-title">审查发现</span><span class="pane-count">尚未审查</span>'
            '</div></div>'
        )
    return (
        '<div class="findings-header">'
        '<div class="pane-title-row">'
        '<span class="pane-title">审查发现</span>'
        f'<span class="pane-count">{shown} / {total} 项</span>'
        '</div>'
        '<div class="risk-summary">'
        f'<span class="legend"><span class="dot dot-high"></span>高 {counts.get("高", 0)}</span>'
        f'<span class="legend"><span class="dot dot-mid"></span>中 {counts.get("中", 0)}</span>'
        f'<span class="legend"><span class="dot dot-low"></span>低 {counts.get("低", 0)}</span>'
        '</div>'
        '</div>'
    )


def render_risk_item(r: dict) -> str:
    level = r.get("risk_level") or ""
    cls = risk_cls(level)
    level_label = RISK_META.get(level, ("neutral", f"{level}风险"))[1]
    category = r.get("category") or ""
    clause_no = r.get("clause_no") or ""
    key_text = " · ".join([x for x in (category, clause_no) if x])
    risk_id = r.get("risk_id") or ""

    inner = []
    if r.get("risk_description"):
        inner.append(
            '<div class="field-label">风险说明</div>'
            f'<p class="risk-desc">{esc_br(r.get("risk_description"))}</p>'
        )
    if r.get("clause_text"):
        inner.append(
            '<div class="clause-quote">'
            '<div class="field-label">对应条款原文</div>'
            f'<div class="quote-text">{esc_br(r.get("clause_text"))}</div>'
            '</div>'
        )
    bases = r.get("legal_basis") or []
    if bases:
        basis_parts = []
        for i, b in enumerate(bases, 1):
            sim = float(b.get("similarity", 0) or 0)
            basis_parts.append(
                '<div class="basis-item">'
                f'<div class="basis-title">[{i}] 《{esc(b.get("law_name", ""))}》{esc(b.get("article", ""))}</div>'
                f'<div class="basis-meta">来源：{esc(b.get("source", ""))} · 相似度 {sim:.3f}</div>'
                f'<div class="basis-excerpt">{esc_br(b.get("excerpt", ""))}</div>'
                '</div>'
            )
        inner.append(
            f'<div class="field-label">引用依据 · {len(bases)} 条</div>{"".join(basis_parts)}'
        )
    else:
        inner.append('<div class="field-label">引用依据</div><p class="field-text">未匹配到明确依据</p>')

    if r.get("legal_reasoning"):
        inner.append(
            '<div class="field-label">依据分析</div>'
            f'<p class="field-text">{esc_br(r.get("legal_reasoning"))}</p>'
        )

    suggestion = r.get("suggestion") or ""
    revised = r.get("revised_clause") or ""
    if suggestion or revised:
        ai_parts = [
            '<div class="ai-block">'
            '<div class="ai-head"><span class="ai-label">AI 建议</span>'
            '<span class="ai-note">供复核参考</span></div>'
        ]
        if suggestion:
            ai_parts.append(f'<p class="ai-text">{esc_br(suggestion)}</p>')
        if revised:
            ai_parts.append(
                '<div class="revised-clause"><div class="field-label">建议修改后的条款</div>'
                f'<div class="revised-text">{esc_br(revised)}</div></div>'
            )
        ai_parts.append('</div>')
        inner.append("".join(ai_parts))

    return (
        f'<details class="risk-item risk-{cls}">'
        '<summary class="risk-summary">'
        '<span class="risk-dot"></span>'
        f'<span class="risk-id">{esc(risk_id)}</span>'
        f'<span class="risk-key">{esc(key_text)}</span>'
        f'<span class="risk-level">{esc(level_label)}</span>'
        '<span class="risk-chevron"></span>'
        '</summary>'
        f'<div class="risk-body">{"".join(inner)}</div>'
        '</details>'
    )


def render_basis_summary(report: dict) -> str:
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
    if not basis_map:
        return '<div class="empty-state">暂无引用依据（可能是风险点均未匹配到依据库内容）。</div>'

    rows = []
    for b in sorted(basis_map.values(), key=lambda x: -x["max_similarity"]):
        risk_ids = "、".join(str(x) for x in b["risk_ids"] if x)
        rows.append(
            '<details class="basis-row">'
            '<summary>'
            f'<span class="basis-short">《{esc(b["law_name"])}》{esc(b["article"])}'
            f'<span style="color:var(--muted-2)"> · 被 {esc(risk_ids)} 引用</span></span>'
            f'<span class="basis-sim">相似度 {b["max_similarity"]:.3f}</span>'
            '</summary>'
            '<div class="basis-body">'
            f'<div><span style="color:var(--muted-2)">来源：</span>{esc(b["source"])}</div>'
            f'<div style="margin-top:5px">{esc_br(b["excerpt"])}</div>'
            '</div>'
            '</details>'
        )
    return (
        f'<div class="summary-note">共引用 {len(basis_map)} 条不同的法规 / 审查规则依据（按引用依据去重）</div>'
        f'<div class="basis-list">{"".join(rows)}</div>'
    )


def render_trace_html(trace: list) -> str:
    if not trace:
        return ""
    call_no = 0
    rows = []
    for item in trace:
        if item.get("step") == "tool_call":
            call_no += 1
            args_text = json.dumps(item.get("args") or {}, ensure_ascii=False, default=str)
            rows.append(
                '<div class="trace-row">'
                f'<span class="trace-idx">{call_no}</span>'
                f'<code>{esc(item.get("tool", ""))}</code>'
                f'<span class="trace-args">{esc(args_text)}</span>'
                '</div>'
            )
        else:
            content = str(item.get("content", "") or "").strip()
            if content:
                rows.append(f'<div class="trace-result">{esc(content)}</div>')
    return (
        f'<details class="trace-box"><summary>工具调用轨迹 · {call_no} 次调用</summary>'
        f'<div class="trace-body">{"".join(rows)}</div></details>'
    )


def render_message_html(role: str, content: str, trace: list | None = None) -> str:
    label = "你" if role == "user" else "合同审查 Agent"
    if role == "user":
        body_html = esc_br(content)
    else:
        body_html = _MD.render(content or "")
    trace_html = render_trace_html(trace or [])
    return (
        f'<div class="msg msg-{role}">'
        f'<div class="msg-role">{label}</div>'
        f'<div class="msg-body">{body_html}</div>'
        f'{trace_html}'
        '</div>'
    )


def render_status_dot(text: str, ok: bool) -> str:
    cls = "dot-pass" if ok else "dot-error"
    return f'<div class="status-row"><span class="dot {cls}"></span>{esc(text)}</div>'


# ---------- 会话状态 ----------
defaults = {
    "auth_token": None,
    "auth_user": None,
    "contract": None,
    "clauses": [],
    "report": None,
    "loaded_contract_id": None,
    "upload_nonce": 0,
    "pending_select": None,
    "pending_delete": None,
    "flash": None,
    "agent_messages": [],
    "agent_session_id": None,
    "agent_last_trace": [],
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


def reset_user_state() -> None:
    """切换账号 / 退出登录时清空与账号相关的页面状态"""
    st.session_state.contract = None
    st.session_state.clauses = []
    st.session_state.report = None
    st.session_state.loaded_contract_id = None
    st.session_state.pending_select = None
    st.session_state.pending_delete = None
    st.session_state.flash = None
    st.session_state.agent_messages = []
    st.session_state.agent_session_id = None
    st.session_state.agent_last_trace = []
    st.session_state.pop("selected_contract_id", None)


def apply_auth(data: dict) -> None:
    st.session_state.auth_token = data.get("token")
    st.session_state.auth_user = data.get("user")
    reset_user_state()
    st.rerun()


# ---------- 登录校验 ----------
auth_user = None
if st.session_state.get("auth_token"):
    me = api_get("/api/auth/me", timeout=5)
    if me and me.get("code") == 0:
        auth_user = (me.get("data") or {}).get("user")
    else:
        st.session_state.auth_token = None
st.session_state.auth_user = auth_user

if not auth_user:
    # 未登录：隐藏侧边栏，仅显示登录 / 注册页
    st.markdown(
        '<style>[data-testid="stSidebar"]{display:none !important;}'
        '[data-testid="stExpandSidebarButton"]{display:none !important;}</style>',
        unsafe_allow_html=True,
    )
    _, auth_col, _ = st.columns([1, 1.5, 1])
    with auth_col:
        with st.container(key="auth_box"):
            st.markdown(
                '<div class="auth-title">企业合同审查与风险提示助手</div>'
                '<div class="auth-sub">登录后使用合同审查与 Agent 对话；同一账号可继续历史问答。</div>',
                unsafe_allow_html=True,
            )
            tab_login, tab_register = st.tabs(["登录", "注册"])

            with tab_login:
                login_error = None
                with st.form("login_form"):
                    login_username = st.text_input(
                        "用户名", key="login_username", placeholder="请输入用户名"
                    )
                    login_password = st.text_input(
                        "密码", type="password", key="login_password", placeholder="请输入密码"
                    )
                    login_btn = st.form_submit_button("登录", type="primary", width="stretch")
                if login_btn:
                    result = api_post(
                        "/api/auth/login",
                        timeout=10,
                        json={"username": login_username, "password": login_password},
                    )
                    if result and result.get("code") == 0:
                        apply_auth(result.get("data") or {})
                    else:
                        login_error = (result or {}).get("msg") or "登录失败"
                if login_error:
                    st.markdown(notice_html(login_error, "error"), unsafe_allow_html=True)

            with tab_register:
                register_error = None
                with st.form("register_form"):
                    register_username = st.text_input(
                        "用户名", key="register_username", placeholder="2~32 个字符，不含空格"
                    )
                    register_password = st.text_input(
                        "密码", type="password", key="register_password", placeholder="至少 6 位"
                    )
                    register_password2 = st.text_input(
                        "确认密码", type="password", key="register_password2", placeholder="再次输入密码"
                    )
                    register_btn = st.form_submit_button("注册并登录", type="primary", width="stretch")
                    st.markdown(
                        '<div class="auth-hint">首个注册账号将继承系统中现有的合同与审查报告；'
                        '之后注册的账号只能看到自己的合同、报告与对话。</div>',
                        unsafe_allow_html=True,
                    )
                if register_btn:
                    if register_password != register_password2:
                        register_error = "两次输入的密码不一致"
                    elif len(register_password) < 6:
                        register_error = "密码至少 6 位"
                    else:
                        result = api_post(
                            "/api/auth/register",
                            timeout=15,
                            json={"username": register_username, "password": register_password},
                        )
                        if result and result.get("code") == 0:
                            apply_auth(result.get("data") or {})
                        else:
                            register_error = (result or {}).get("msg") or "注册失败"
                if register_error:
                    st.markdown(notice_html(register_error, "error"), unsafe_allow_html=True)
    st.stop()

auth_token = st.session_state.get("auth_token")



# ============================================
# 公共部件
# ============================================
def show_flash() -> None:
    """主区域顶部通知（来自上一轮操作）"""
    if st.session_state.flash:
        st.markdown(notice_html(st.session_state.flash), unsafe_allow_html=True)
        st.session_state.flash = None


def render_sidebar_header() -> None:
    """侧边栏顶部（所有页面共用）：品牌、当前账号、退出登录、页面导航"""
    st.markdown(
        '<div class="side-brand">合同审查工作台</div>'
        '<div class="side-sub">企业合同审查与风险提示助手</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="side-user">当前账号：<b>{esc(auth_user.get("username", ""))}</b></div>',
        unsafe_allow_html=True,
    )
    if st.button("退出登录", width="stretch", key="logout_btn"):
        api_post("/api/auth/logout", timeout=5)
        st.session_state.auth_token = None
        st.session_state.auth_user = None
        reset_user_state()
        st.rerun()

    st.markdown('<div class="hairline"></div>', unsafe_allow_html=True)

    with st.container(key="side_page_nav"):
        st.page_link(PAGE_REVIEW, label="合同审查", width="stretch")
        st.page_link(PAGE_AGENT, label="Agent 对话", width="stretch")
        st.page_link(PAGE_CONSULT, label="法律咨询", width="stretch")

    st.markdown('<div class="hairline"></div>', unsafe_allow_html=True)


# ============================================
# 页面一：合同审查
# ============================================
def page_review() -> None:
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
            st.session_state.flash = "合同已删除"
        else:
            st.session_state.flash = f"删除失败：{(result or {}).get('msg', '后端无响应')}"
        st.rerun()

    # 处理上一轮上传成功后切换到新合同
    if st.session_state.pending_select:
        st.session_state["selected_contract_id"] = st.session_state.pending_select
        st.session_state.pending_select = None


    # ---------- 侧边栏 ----------
    with st.sidebar:
        render_sidebar_header()

        health = api_get("/health", timeout=2)
        if health and health.get("code") == 0:
            st.markdown(render_status_dot("后端服务正常", True), unsafe_allow_html=True)
        else:
            st.markdown(
                render_status_dot("后端服务未启动（uvicorn app.main:app --port 8001）", False),
                unsafe_allow_html=True,
            )

        reg_status = api_get("/api/regulations/status", timeout=5)
        if reg_status and reg_status.get("code") == 0:
            reg_data = reg_status.get("data") or {}
            sources = reg_data.get("sources") or {}
            source_html = "".join(
                f"<span>《{esc(name)}》{esc(count)} 条</span>" for name, count in sources.items()
            )
            st.markdown(
                '<div class="reg-box">'
                f'<div>依据库 <b>{esc(reg_data.get("document_count", 0))}</b> 条 · '
                f'<b>{esc(reg_data.get("source_count", 0))}</b> 个来源</div>'
                f'<div class="reg-list">{source_html}</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="reg-box">依据库状态暂不可用（需配置 DEEPSEEK_API_KEY）</div>',
                unsafe_allow_html=True,
            )

        if st.button("重新加载依据库", width="stretch"):
            with st.spinner("正在重新向量化依据库..."):
                result = api_post("/api/regulations/reload", timeout=300)
            if result and result.get("code") == 0:
                st.session_state.flash = f"依据库已重建：{(result.get('data') or {}).get('loaded', 0)} 条"
                st.rerun()
            else:
                st.session_state.flash = f"重建失败：{(result or {}).get('msg', '后端无响应')}"
                st.rerun()

        st.markdown('<div class="hairline"></div>', unsafe_allow_html=True)

        # 已上传合同
        st.markdown('<div class="side-section-label">已上传合同</div>', unsafe_allow_html=True)
        contracts_resp = api_get("/api/contracts", timeout=5)
        contracts = (contracts_resp or {}).get("data", {}).get("contracts", []) if contracts_resp else []

        if contracts:
            ids = [c["contract_id"] for c in contracts]
            labels = {
                c["contract_id"]: (
                    f"{c['filename']} · {c.get('clause_count', 0)} 条"
                    f"{' · ' + c['overall_risk_level'] + '风险' if c.get('overall_risk_level') else ''}"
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
                label_visibility="collapsed",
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

            if st.button("删除当前合同", width="stretch"):
                st.session_state.pending_delete = selected_id
                st.rerun()
        else:
            st.markdown('<div class="reg-box">暂无已上传合同</div>', unsafe_allow_html=True)

        st.markdown('<div class="hairline"></div>', unsafe_allow_html=True)

        # 上传合同
        st.markdown('<div class="side-section-label">上传合同</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="side-sub">支持 PDF / DOCX / TXT / MD，单个文件不超过 10 MB</div>',
            unsafe_allow_html=True,
        )
        uploaded_file = st.file_uploader(
            "选择合同文件",
            type=["txt", "md", "docx", "pdf"],
            key=f"uploader_{st.session_state.upload_nonce}",
            label_visibility="collapsed",
        )
        upload_clicked = st.button("上传并解析", width="stretch", disabled=uploaded_file is None)
        if upload_clicked and uploaded_file is not None:
            with st.spinner("正在解析合同并写入向量库..."):
                result = api_post(
                    "/api/contracts/upload",
                    timeout=120,
                    files={
                        "file": (
                            uploaded_file.name,
                            uploaded_file.getvalue(),
                            uploaded_file.type or "application/octet-stream",
                        )
                    },
                )
            if result and result.get("code") == 0:
                info = result.get("data") or {}
                st.session_state.pending_select = info.get("contract_id")
                st.session_state.upload_nonce += 1
                st.session_state.flash = (
                    f"合同上传成功：{info.get('filename')}（切分 {info.get('clause_count', 0)} 条条款）"
                )
                st.rerun()
            else:
                st.session_state.flash = f"上传失败：{(result or {}).get('msg', '后端无响应')}"
                st.rerun()

        st.markdown('<div class="hairline"></div>', unsafe_allow_html=True)

        # 审查设置
        st.markdown('<div class="side-section-label">审查设置</div>', unsafe_allow_html=True)
        top_k = st.slider("每条条款检索依据条数 top_k", min_value=1, max_value=6, value=3, step=1)
        temperature = st.slider(
            "temperature",
            min_value=0.0,
            max_value=1.0,
            value=float(config.DEFAULT_TEMPERATURE),
            step=0.1,
        )


    show_flash()

    contract = st.session_state.contract
    clauses = st.session_state.clauses or []
    report = st.session_state.report

    if contract:
        with st.container(key="workbench_topbar"):
            head_col, action_col = st.columns([5, 1], vertical_alignment="bottom")
            with head_col:
                st.markdown(render_topbar(contract, clauses, report), unsafe_allow_html=True)
            with action_col:
                review_clicked = st.button(
                    "开始智能审查",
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
                st.session_state.flash = "合同审查完成"
                st.rerun()
            else:
                st.markdown(
                    notice_html(f"审查失败：{(result or {}).get('msg', '后端无响应')}", "error"),
                    unsafe_allow_html=True,
                )

        left_col, right_col = st.columns([1.38, 1], gap="large")

        # 左栏：合同原文阅读区（独立小页面滚动）
        with left_col:
            with st.container(key="reader_panel", height=760):
                st.markdown(render_reader(contract, clauses, report), unsafe_allow_html=True)
            inject_clause_nav_js()

        # 右栏：审查发现 / 依据 / 导出（独立小页面滚动）
        with right_col:
            with st.container(key="findings_panel", height=760):
                if report:
                    missing = report.get("missing_clauses") or []
                    warnings = report.get("warnings") or []
                    if missing:
                        st.markdown(
                            notice_html("未发现以下关键条款，建议补充：" + "、".join(missing), "warn"),
                            unsafe_allow_html=True,
                        )
                    for warning in warnings:
                        st.markdown(notice_html(warning, "warn"), unsafe_allow_html=True)

                    meta_bits = []
                    if report.get("contract_type"):
                        meta_bits.append(f"合同类型：{esc(report['contract_type'])}")
                    if report.get("parties"):
                        meta_bits.append(f"当事人：{esc('、'.join(report['parties']))}")
                    if report.get("summary"):
                        meta_bits.append(f"概述：{esc(report['summary'])}")
                    meta_bits.append(
                        f"模型：{esc(report.get('model', '—'))} · 依据库 {esc(report.get('knowledge_count', 0))} 条"
                    )
                    st.markdown(
                        '<div class="doc-meta" style="margin:0 0 8px">'
                        + '<span class="sep">·</span>'.join(meta_bits)
                        + '</div>',
                        unsafe_allow_html=True,
                    )

                    sub_risks, sub_basis, sub_export = st.tabs(["风险发现", "引用依据", "导出报告"])

                    with sub_risks:
                        risks = report.get("risks") or []
                        with st.container(key="findings_toolbar"):
                            level_filter = st.multiselect(
                                "按风险等级筛选",
                                options=RISK_LEVELS,
                                default=RISK_LEVELS,
                                key="risk_level_filter",
                                label_visibility="collapsed",
                            )
                            shown = [r for r in risks if r.get("risk_level") in level_filter] if level_filter else []
                            st.markdown(
                                render_findings_header(report, len(shown), len(risks)),
                                unsafe_allow_html=True,
                            )
                        if not risks:
                            st.markdown(
                                '<div class="empty-state">未发现风险点</div>',
                                unsafe_allow_html=True,
                            )
                        elif not shown:
                            st.markdown(
                                '<div class="empty-state">没有符合筛选条件的风险点</div>',
                                unsafe_allow_html=True,
                            )
                        else:
                            st.markdown(
                                '<div class="risk-list">'
                                + "".join(render_risk_item(r) for r in shown)
                                + "</div>",
                                unsafe_allow_html=True,
                            )

                    with sub_basis:
                        st.markdown(render_basis_summary(report), unsafe_allow_html=True)

                    with sub_export:
                        md_text = build_markdown_report(report)
                        json_text = json.dumps(report, ensure_ascii=False, indent=2)
                        stem = Path(report.get("filename") or "contract").stem
                        col_md, col_json = st.columns(2)
                        with col_md:
                            st.download_button(
                                "下载 Markdown 报告",
                                data=md_text,
                                file_name=f"审查报告_{stem}.md",
                                mime="text/markdown",
                                width="stretch",
                            )
                        with col_json:
                            st.download_button(
                                "下载 JSON 报告",
                                data=json_text,
                                file_name=f"审查报告_{stem}.json",
                                mime="application/json",
                                width="stretch",
                            )
                        st.markdown(
                            '<details class="preview-panel" open>'
                            '<summary>报告预览（Markdown）</summary>'
                            f'<div class="md-preview">{esc_br(md_text)}</div>'
                            '</details>',
                            unsafe_allow_html=True,
                        )
                else:
                    st.markdown(
                        notice_html("尚未生成审查报告，点击右上方「开始智能审查」生成（条款抽取 + 风险点识别 + 引用依据 + 修改建议）。"),
                        unsafe_allow_html=True,
                    )
    else:
        st.markdown(
            '<div class="empty-state">'
            '<div class="empty-title">选择或上传一份合同开始审查</div>'
            '在左侧「已上传合同」中选择合同，或在「上传合同」中上传 PDF / DOCX / TXT / MD 文件。'
            '<div class="steps">使用流程：上传合同 → 自动解析切分条款 → 开始智能审查 → '
            '在右侧查看风险点、引用依据与修改建议，并导出审查报告。</div>'
            '</div>',
            unsafe_allow_html=True,
        )


# ============================================
# 页面二：Agent 对话
# ============================================
def load_agent_session(sid: str) -> None:
    """切换到指定历史会话：读取消息并刷新页面"""
    st.session_state.agent_session_id = sid
    msgs_resp = api_get(f"/api/agent/sessions/{sid}/messages", timeout=10)
    if msgs_resp and msgs_resp.get("code") == 0:
        loaded = (msgs_resp.get("data") or {}).get("messages") or []
        st.session_state.agent_messages = [
            {
                "role": m.get("role", "assistant"),
                "content": m.get("content", ""),
                "trace": m.get("trace") or [],
            }
            for m in loaded
        ]
        st.session_state.agent_last_trace = []
    else:
        st.session_state.flash = (
            f"加载历史对话失败：{(msgs_resp or {}).get('msg', '后端无响应')}"
        )
    st.rerun()


def delete_agent_session(sid: str) -> None:
    """删除指定历史会话；若删的是当前会话则清空聊天区"""
    res = api_delete(f"/api/agent/sessions/{sid}", timeout=10)
    if res and res.get("code") == 0:
        if st.session_state.get("agent_session_id") == sid:
            st.session_state.agent_session_id = None
            st.session_state.agent_messages = []
            st.session_state.agent_last_trace = []
        st.session_state.flash = "对话已删除"
    else:
        st.session_state.flash = f"删除对话失败：{(res or {}).get('msg', '后端无响应')}"
    st.rerun()


def page_agent() -> None:
    show_flash()

    sessions_resp = api_get("/api/agent/sessions", timeout=5)
    agent_sessions = (
        ((sessions_resp or {}).get("data") or {}).get("sessions", []) if sessions_resp else []
    )

    # 首次进入 / 未选择会话时：自动加载最近一次历史对话，便于同一账号继续提问
    if st.session_state.agent_session_id is None and agent_sessions:
        latest = agent_sessions[0]
        st.session_state.agent_session_id = latest.get("id")
        msgs_resp = api_get(
            f"/api/agent/sessions/{latest.get('id')}/messages", timeout=10
        )
        if msgs_resp and msgs_resp.get("code") == 0:
            loaded = (msgs_resp.get("data") or {}).get("messages") or []
            st.session_state.agent_messages = [
                {
                    "role": m.get("role", "assistant"),
                    "content": m.get("content", ""),
                    "trace": m.get("trace") or [],
                }
                for m in loaded
            ]

    # ---------- 侧边栏：账号 + 我的对话 + 后端状态 ----------
    with st.sidebar:
        render_sidebar_header()

        if st.button("新建对话", width="stretch", key="agent_new_chat"):
            res = api_post("/api/agent/sessions", timeout=10, json={})
            if res and res.get("code") == 0:
                session = (res.get("data") or {}).get("session") or {}
                st.session_state.agent_session_id = session.get("id")
                st.session_state.agent_messages = []
                st.session_state.agent_last_trace = []
            else:
                st.session_state.flash = (
                    f"新建对话失败：{(res or {}).get('msg', '后端无响应')}"
                )
            st.rerun()

        st.markdown(
            f'<div class="side-section-label">我的对话（{len(agent_sessions)}）</div>',
            unsafe_allow_html=True,
        )
        with st.container(key="agent_sessions_box"):
            if agent_sessions:
                for s in agent_sessions[:30]:
                    sid = s.get("id") or ""
                    title = s.get("title") or "新对话"
                    active = sid == st.session_state.get("agent_session_id")
                    label = ("● " if active else "") + title
                    row_title, row_del = st.columns([6, 1], vertical_alignment="center")
                    with row_title:
                        if st.button(
                            label,
                            key=f"agent_session_{sid}",
                            width="stretch",
                            help=title,
                        ):
                            load_agent_session(sid)
                    with row_del:
                        if st.button(
                            "✕",
                            key=f"agent_session_del_{sid}",
                            help="删除该对话",
                        ):
                            delete_agent_session(sid)
            else:
                st.markdown(
                    '<div class="reg-box">暂无历史对话</div>', unsafe_allow_html=True
                )

        st.markdown('<div class="hairline"></div>', unsafe_allow_html=True)

        health = api_get("/health", timeout=2)
        if health and health.get("code") == 0:
            st.markdown(render_status_dot("后端服务正常", True), unsafe_allow_html=True)
        else:
            st.markdown(
                render_status_dot("后端服务未启动（uvicorn app.main:app --port 8001）", False),
                unsafe_allow_html=True,
            )

    # ---------- 主区域：单栏聊天 ----------
    st.markdown(
        '<div class="agent-head"><div>'
        '<div class="agent-title">合同审查 Agent</div>'
        '<div class="agent-sub">Agent 会根据问题自主调用工具：查询合同 / 查看条款 / 检索法规依据 / '
        '读取审查报告 / 执行审查 / 安全计算（同一会话支持多轮记忆）</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    current = st.session_state.contract or {}
    if current:
        st.markdown(
            f'<div class="doc-meta" style="margin:2px 0 4px">当前选中合同：{esc(current.get("filename", ""))}'
            f'（ID：{esc(current.get("contract_id", ""))}）；也可直接说“审查当前合同”或指定合同 ID / 文件名。</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="doc-meta" style="margin:2px 0 4px">尚未选择合同：可先上传合同，或直接问“有哪些已上传的合同？”</div>',
            unsafe_allow_html=True,
        )

    if not st.session_state.agent_messages:
        st.markdown('<div class="examples-label">示例问题</div>', unsafe_allow_html=True)
        example_questions = [
            "现在有哪些已上传的合同？",
            "帮我查看当前选中合同的条款",
            "检索“违约金过高”相关的法规依据",
            "当前合同的审查结果里有哪些高风险点？",
        ]
        with st.container(key="agent_examples"):
            ex_cols = st.columns(4)
            for i, q in enumerate(example_questions):
                with ex_cols[i % 4]:
                    if st.button(q, key=f"agent_ex_{i}", width="stretch"):
                        st.session_state.agent_pending_prompt = q
                        st.rerun()

    st.markdown('<div class="hairline"></div>', unsafe_allow_html=True)

    if st.session_state.agent_messages:
        thread_html = "".join(
            render_message_html(m["role"], m.get("content", ""), m.get("trace"))
            for m in st.session_state.agent_messages
        )
        st.markdown(f'<div class="agent-thread">{thread_html}</div>', unsafe_allow_html=True)
    else:
        st.markdown(
            '<div class="empty-state">暂无对话记录。可从上方示例问题开始，或在下方输入你的问题。</div>',
            unsafe_allow_html=True,
        )

    agent_prompt = st.chat_input(
        "向合同审查 Agent 提问，例如：帮我审查当前合同的风险（明确要求才会触发完整审查）",
        submit_mode="disable",
        key="agent_chat_input",
    )
    if not agent_prompt:
        agent_prompt = st.session_state.pop("agent_pending_prompt", None)

    if agent_prompt:
        st.session_state.agent_messages.append({"role": "user", "content": agent_prompt})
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
        else:
            reply = f"Agent 调用失败：{(result or {}).get('msg', '后端无响应')}"
            trace = []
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


# ============================================
# 页面三：法律咨询
# ============================================
CONSULT_LAWYERS = [
    "赵律师",
    "钱律师",
    "孙律师",
    "李律师",
    "周律师",
    "吴律师",
    "郑律师",
    "王律师",
]

_AVATAR_SVG = (
    '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
    '<circle cx="12" cy="8" r="4"/>'
    '<path d="M4 21c0-4 3.6-6.5 8-6.5s8 2.5 8 6.5v1H4z"/>'
    "</svg>"
)


def page_consult() -> None:
    show_flash()

    with st.sidebar:
        render_sidebar_header()

        health = api_get("/health", timeout=2)
        if health and health.get("code") == 0:
            st.markdown(render_status_dot("后端服务正常", True), unsafe_allow_html=True)
        else:
            st.markdown(
                render_status_dot("后端服务未启动（uvicorn app.main:app --port 8001）", False),
                unsafe_allow_html=True,
            )

    st.markdown(
        '<div class="agent-head"><div>'
        '<div class="agent-title">法律咨询</div>'
        '<div class="agent-sub">专业律师联系方式</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    cards = "".join(
        '<div class="lawyer-card">'
        f'<div class="lawyer-avatar">{_AVATAR_SVG}</div>'
        f'<div class="lawyer-name">{name}</div>'
        '<div class="lawyer-phone">联系电话：*******</div>'
        '</div>'
        for name in CONSULT_LAWYERS
    )
    st.markdown(f'<div class="consult-grid">{cards}</div>', unsafe_allow_html=True)


# ============================================
# 页面导航：合同审查 / Agent 对话 / 法律咨询（独立页面）
# ============================================
PAGE_REVIEW = st.Page(page_review, title="合同审查", default=True)
PAGE_AGENT = st.Page(page_agent, title="Agent 对话", url_path="agent")
PAGE_CONSULT = st.Page(page_consult, title="法律咨询", url_path="consult")

# 默认导航隐藏，由各页面侧边栏顶部的 render_sidebar_header() 用 st.page_link 渲染，
# 这样「合同审查工作台 / 当前账号」可以放在页面导航上方
nav = st.navigation([PAGE_REVIEW, PAGE_AGENT, PAGE_CONSULT], position="hidden")
nav.run()
