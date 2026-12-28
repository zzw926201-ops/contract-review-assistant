# 企业合同审查与风险提示助手

基于 **FastAPI + LangChain + Chroma + 结构化输出 + Streamlit** 的合同审查辅助系统：上传合同后自动完成**条款抽取、风险点识别、引用依据、修改建议**，并生成可导出的审查报告；内置合同审查 **Agent 对话模式**，可自主调用工具查询合同、检索法规、查看/生成审查报告。

> 说明：内置法规依据库与 AI 审查结论仅用于学习与辅助参考，不构成正式法律意见；正式签署合同前请咨询专业律师。

## 核心功能

| 功能 | 说明 |
| --- | --- |
| **合同上传** | 支持 `.pdf / .docx / .txt / .md`，解析全文并按“第X条 / 数字编号 / 段落”切分为条款，写入 Chroma `contracts` 集合（重启可复查） |
| **条款抽取** | `ChatPromptTemplate + ChatOpenAI.with_structured_output`，输出条款编号、类别（8 类 + 其他）、标题、摘要、初筛风险；条款原文由后端保留，避免大模型改写 |
| **风险点识别** | 按 8 类常见风险（主体资格、标的与价款、付款条款、交付与验收、违约责任、解除与终止、保密与知识产权、争议解决）识别风险，分高/中/低三级，并检查缺失的必备条款 |
| **引用依据** | 每条条款到 Chroma `regulations` 集合检索法规/审查规则依据，仅允许大模型按检索编号引用，后端映射为真实依据（法规名、条号、来源、原文、相似度），不编造法条 |
| **修改建议** | 每个风险点给出风险说明、依据分析、可执行的修改建议，以及可直接替换原条款的“建议修改后的条款” |
| **审查报告** | 报告 JSON 落盘 `data/reports/`，前端支持 Markdown / JSON 导出 |
| **Agent 对话** | 基于 LangChain `create_agent` + `InMemorySaver` 多轮记忆，支持合同列表、条款查看、法规检索、报告查询、执行审查、安全计算 6 个工具，返回回答与工具调用轨迹 |

## 技术栈

- **后端**：FastAPI、Uvicorn、Pydantic、python-multipart
- **大模型**：DeepSeek（通过 `langchain-openai` 的 `ChatOpenAI` 指向 OpenAI 兼容接口）
- **RAG / 向量库**：LangChain、LangGraph、ChromaDB（持久化）、BGE-small-zh（`BAAI/bge-small-zh-v1.5`）
- **文档解析**：pypdf、python-docx
- **前端**：Streamlit（+ requests、pandas）
- **语言**：Python 3.11+

## 处理流程

```
上传合同 (PDF/DOCX/TXT/MD)
   │  解析 + 条款切分（保留条款号/标题/页码）
   ▼
Chroma contracts 集合（按合同/条款存储，metadata 含 contract_id、clause_no）
   │
   ├─ ① 条款抽取：LLM 结构化输出 ClauseExtractionResult（分类/标题/摘要/初筛）
   │
   ├─ ② 引用依据：每条条款检索 Chroma regulations 集合（法规条文 + 企业审查规则）
   │
   ├─ ③ 风险识别：LLM 结合条款原文与检索依据，结构化输出 RiskReviewBatch
   │       ↳ 后端按 basis_refs 编号映射为真实依据，过滤不存在的条款编号
   │
   ├─ ④ 缺失条款检查：8 类必备条款缺失时生成中等风险提示与补充建议
   │
   └─ ⑤ 排序编号 → 审查报告 ReviewReport → data/reports/{contract_id}.json
```

### Agent 对话模式

```
用户问题（前端「🤖 Agent 对话」页签）
   │  POST /api/agent/chat（session_id 多轮会话）
   ▼
AgentService（create_agent + InMemorySaver）
   ├─ list_contracts          列出已上传合同
   ├─ get_contract_clauses    查看合同条款原文
   ├─ search_regulations      检索法规/审查依据库
   ├─ get_review_report       读取已生成的审查报告（可按风险等级筛选）
   ├─ review_contract         执行完整智能审查并生成报告（需用户明确要求）
   └─ calculate               安全数学计算（违约金/比例/金额等）
   ▼
返回 reply + trace（工具调用轨迹）
```

## 目录结构

```
contract-review-assistant/
├── app/
│   ├── main.py                         # FastAPI 入口与全部接口
│   ├── config.py                       # 统一读取根目录 .env 配置
│   ├── core/
│   │   └── responses.py                # 统一响应 {code,msg,data} 与全局异常处理
│   ├── agent/
│   │   ├── agent_service.py            # Agent 服务（create_agent + InMemorySaver + 轨迹提取）
│   │   └── tools.py                    # Agent 6 个工具（合同/条款/依据/报告/审查/计算）
│   ├── schemas/
│   │   └── review.py                   # 结构化输出 Pydantic 模型
│   ├── prompts/
│   │   ├── system_prompts.py           # 条款抽取/风险审查 Prompt 与缺失条款提示
│   │   └── agent_prompts.py            # Agent 系统提示词
│   ├── rag/
│   │   ├── embeddings.py               # BGE 向量函数封装
│   │   ├── contract_parser.py          # 合同解析与条款切分（pdf/docx/txt/md）
│   │   ├── knowledge_base.py           # 法规/审查规则依据库加载
│   │   └── vector_store.py             # Chroma 持久化封装（add/search/get/delete/clear/count）
│   ├── services/
│   │   ├── contract_service.py         # 合同上传、条款查询、列表、删除
│   │   └── review_service.py           # 条款抽取 + 依据检索 + 风险识别 + 报告
│   └── knowledge_base/
│       ├── 民法典合同编审查依据.md       # 内置《民法典》合同编条文摘录与审查要点
│       └── 企业合同审查规则.md           # 内置企业合同审查通用规则（10 条）
├── frontend/
│   └── streamlit_app.py                # Streamlit 前端（默认 8502 端口）
├── .streamlit/config.toml              # Streamlit 端口配置（8502）
├── samples/
│   └── 采购合同_示例.txt                # 含多种风险条款的示例合同
├── data/                               # 本地运行数据（gitignore）
│   ├── contracts.json                  # 合同索引
│   ├── uploads/                        # 上传合同原文件留档
│   └── reports/                        # 审查报告 JSON
├── chroma_db/                          # Chroma 持久化向量库（gitignore，本地生成）
├── .env / .env.example                 # 运行配置（.env 不提交）
├── requirements.txt                    # 核心依赖
├── test_1_parser.py                    # 测试1：解析与条款切分
├── test_2_chroma.py                    # 测试2：依据库向量化与检索
├── test_3_api.py                       # 测试3：FastAPI 接口（TestClient）
├── test_4_e2e.py                       # 测试4：端到端审查（调用 DeepSeek）
└── test_agent.py                       # Agent 独立测试（真实调用 DeepSeek）
```

## 环境搭建

```powershell
# 克隆仓库并进入项目目录
git clone https://github.com/zzw926201-ops/contract-review-assistant.git
cd contract-review-assistant

# 1) 创建虚拟环境（建议 Python 3.11+）
python -m venv venv

# 2) 安装依赖
.\venv\Scripts\python.exe -m pip install -r requirements.txt
# macOS / Linux：source venv/bin/activate && pip install -r requirements.txt

# 3) 配置 .env：复制 .env.example 为 .env，填入真实 DEEPSEEK_API_KEY
#    .env 已在 .gitignore 中忽略，不会提交 Git
```

## 启动方式

```powershell
# 终端1：启动后端（默认 http://127.0.0.1:8001，接口文档 /docs）
cd contract-review-assistant
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8001

# 终端2：启动前端（默认 http://127.0.0.1:8502）
cd contract-review-assistant
.\venv\Scripts\streamlit.exe run frontend\streamlit_app.py
```

> 端口说明：后端默认 `8001`、前端默认 `8502`（`.streamlit/config.toml`），避免与 8000/8501 上的其他项目冲突。
> 需修改端口时改 `.env` 的 `HOST/PORT`（前端会自动跟随 `config.PORT`），或前端加 `--server.port 8502`。
> 首次启动/重建依据库时会用 BGE 模型向量化 `app/knowledge_base` 下的依据（约几十秒），之后复用 `chroma_db/` 持久化数据。

## 使用流程

1. 打开前端 `http://127.0.0.1:8502`（后端需先启动）。
2. 在“上传合同”区域选择合同文件（可先用 `samples/采购合同_示例.txt` 体验），点击**上传并解析**。
3. 查看自动切分的条款列表，点击右上角 **🚀 开始智能审查**（约 30~120 秒）。
4. 查看审查报告：
   - **条款抽取**：条款号 / 类别 / 标题 / 初筛风险 / 摘要 / 原文；
   - **风险点与修改建议**：按高/中/低风险筛选，展开可见风险说明、对应条款原文、引用依据（法规名/条号/来源/相似度/原文）、依据分析、修改建议与建议条款；
   - **引用依据汇总**：去重汇总被引用的法规/规则及其关联风险；
   - **导出报告**：下载 Markdown / JSON 报告。
5. 侧边栏可切换已上传合同、删除合同、重建依据库、调整 `top_k` 与 `temperature`。
6. 切换到 **🤖 Agent 对话** 页签可与合同审查 Agent 多轮对话，查看工具调用轨迹；点击“新建对话”可重置会话记忆。

## 接口一览（后端 `http://127.0.0.1:8001`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 服务信息 |
| GET | `/health` | 健康检查 |
| GET | `/api/regulations/status` | 依据库状态（条数/来源/分类/相似度阈值） |
| POST | `/api/regulations/reload` | 重新读取 `app/knowledge_base` 并重建 Chroma `regulations` 集合 |
| POST | `/api/regulations/search` | 仅检索依据库（`query`, `top_k`），不调用大模型 |
| POST | `/api/contracts/upload` | 上传合同（multipart 字段 `file`），解析切分并写入 Chroma |
| GET | `/api/contracts` | 已上传合同列表 |
| GET | `/api/contracts/{contract_id}` | 合同信息与条款 |
| GET | `/api/contracts/{contract_id}/clauses` | 合同条款列表 |
| DELETE | `/api/contracts/{contract_id}` | 删除合同（Chroma 条款 + 报告 + 原文件） |
| POST | `/api/review` | 执行合同审查（`contract_id`, 可选 `top_k`, `temperature`），返回完整报告 |
| GET | `/api/reviews` | 审查报告摘要列表 |
| GET | `/api/reviews/{contract_id}` | 获取该合同最近一次审查报告 |
| POST | `/api/agent/chat` | Agent 对话（`message`, 可选 `session_id`），返回 `reply` 与工具调用轨迹 `trace` |

统一响应结构：`{"code": 0, "msg": "success", "data": ...}`；参数校验失败返回 400、未知异常返回 500，均为同一结构。

## 环境变量（根目录 `.env`）

```dotenv
# DeepSeek
DEEPSEEK_API_KEY=sk-xxxxxxxx
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
BASE_URL=https://api.deepseek.com/v1

# 服务
HOST=127.0.0.1
PORT=8001
MAX_HISTORY=20
DEFAULT_TEMPERATURE=0.2

# Embedding / Chroma
HF_ENDPOINT=https://hf-mirror.com
EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
CHROMA_DB_DIR=chroma_db
REGULATIONS_COLLECTION=regulations
CONTRACTS_COLLECTION=contracts

# 合同审查与依据库
REGULATIONS_DIR=app/knowledge_base
REG_RETRIEVAL_TOP_K=3
REG_SIMILARITY_THRESHOLD=0.35
MAX_UPLOAD_SIZE_MB=10
REPORTS_DIR=data/reports
UPLOADS_DIR=data/uploads
```

## 依据库说明（如何追加自己的制度/法规）

- 内置依据库位于 `app/knowledge_base/`：
  - `民法典合同编审查依据.md`：按 `## 条文号 标题` 分块，块内用 `【分类】` 标注风险类别，`【条文】`/`【审查要点】` 为内容；
  - `企业合同审查规则.md`：10 条合同审查通用规则。
- 追加方式：把 `.md / .txt / .docx / .pdf` 文件放入 `app/knowledge_base/`（建议 `.md` 采用上面的 `##` 分块格式，检索与引用条号更准确），然后在前端侧边栏点击**重新加载依据库**，或调用 `POST /api/regulations/reload`。
- 每次检索按 `REG_SIMILARITY_THRESHOLD`（默认 0.35）过滤，若全部低于阈值则保底返回最相关的 1 条；大模型只能引用提示中出现的依据编号，引用依据由后端映射，避免编造法条。

## 结构化输出模型（`app/schemas/review.py`）

- `ClauseExtractionResult`：`contract_type / parties / summary / clauses[{clause_no, clause_type, title, summary, risk_hint}]`
- `RiskReviewBatch`：`risks[{clause_no, category, risk_level, risk_description, basis_refs, legal_reasoning, suggestion, revised_clause}]`
- `ReviewReport`：`review_id / contract_id / filename / overall_risk_level / risk_counts / clauses / risks / missing_clauses / warnings / model / knowledge_count / created_at`
- `RiskItem.legal_basis`：`[{law_name, article, title, source, excerpt, similarity}]`

## 测试与验证脚本

```powershell
cd contract-review-assistant

# 测试1：合同解析与条款切分（无需模型）
.\venv\Scripts\python.exe test_1_parser.py

# 测试2：把依据库向量化写入 Chroma 并测试检索（无需大模型）
.\venv\Scripts\python.exe test_2_chroma.py

# 测试3：FastAPI 接口测试（TestClient，无需大模型）
.\venv\Scripts\python.exe test_3_api.py

# 测试4：端到端上传示例合同并调用 DeepSeek 审查（耗时约 1~3 分钟）
.\venv\Scripts\python.exe test_4_e2e.py

# 测试5：合同审查 Agent 独立测试（真实调用 DeepSeek，含完整审查，耗时较长）
.\venv\Scripts\python.exe test_agent.py
```

## 注意事项

- `.env`、`chroma_db/`、`data/`（上传合同、报告、索引）已在 `.gitignore` 中忽略，不提交 Git。
- 扫描件 PDF 无法直接提取文本（需要 OCR），上传后会提示“未能提取到文本”。
- 单次审查最多处理 `MAX_REVIEW_CLAUSES`（默认 30）条条款，超出会在报告 `warnings` 中提示。
- Chroma 两个集合共用 `chroma_db/` 目录与 BGE 向量模型（cosine 距离，`similarity = 1 - distance`）；如需重置，删除 `chroma_db/` 后重启或调用重建依据库即可重新生成。
