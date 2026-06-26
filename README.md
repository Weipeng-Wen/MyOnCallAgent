# 智能 OnCall 助手 · SuperBizAgent

> 面向企业运维场景的智能 Agent 应用：集成 **RAG 知识库问答**、**AIOps 自动诊断**、**MCP 工具调用**、**Web 对话界面**，帮助 OnCall 同学更快完成告警定位、日志排查、监控分析与经验沉淀。

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Async-green)
![LangChain](https://img.shields.io/badge/LangChain-Agent-orange)
![LangGraph](https://img.shields.io/badge/LangGraph-Workflow-purple)
![Milvus](https://img.shields.io/badge/Milvus-VectorDB-teal)
![MCP](https://img.shields.io/badge/MCP-Tools-black)

---

## ✨ 项目亮点

| 亮点 | 说明 |
|---|---|
| 🤖 Agent 化对话 | 基于 LangChain `create_agent` 构建可调用工具的智能助手，支持普通问答和 SSE 流式输出。 |
| 📚 RAG 知识库 | 支持上传 `.txt` / `.md` 文件，自动切分、Embedding、写入 Milvus，并在问答和诊断规划中召回经验文档。 |
| 🧠 Plan-Execute-Replan | AIOps 诊断采用 LangGraph 状态图，将复杂排障任务拆为“规划 → 执行 → 重规划/报告”的闭环。 |
| 🔌 MCP 工具生态 | 通过 `langchain-mcp-adapters` 接入多个 MCP Server，当前包含腾讯云 CLS 日志查询和本地监控指标工具。 |
| 🛡️ 工具重试与防呆 | MCP 调用带重试拦截器；CLS 查询防止使用 `your-topic-id` 等占位符误打真实云 API。 |
| 🧾 结构化诊断报告 | AIOps 最终输出 Markdown 告警分析报告，强调基于真实工具结果，不编造数据。 |
| 🌐 开箱即用 Web UI | 提供静态前端页面，支持快速对话、流式对话、文件上传、历史对话、本地 Markdown 渲染。 |
| 📊 向量库可视化 | `vector-database.yml` 同时启动 Milvus、etcd、MinIO 与 Attu，便于查看向量库状态。 |

---

## 🧱 技术栈

| 层级 | 技术 / 组件 | 用途 |
|---|---|---|
| Web 服务 | FastAPI、Uvicorn、SSE Starlette | API 路由、静态页面托管、流式响应 |
| Agent 编排 | LangChain、LangGraph | 对话 Agent、AIOps 工作流、工具调用 |
| LLM | OpenAI-compatible API、通义千问 / ModelScope / DashScope 配置 | 计划生成、步骤执行、报告生成、普通问答 |
| Embedding | DashScope `text-embedding-v4` | 文档向量化 |
| 向量数据库 | Milvus、pymilvus、langchain-milvus | 知识库向量存储与相似度检索 |
| 文档处理 | LangChain Text Splitters | Markdown 标题切分、递归字符切分、小片段合并 |
| MCP | FastMCP、langchain-mcp-adapters | 暴露和接入日志、监控等外部运维工具 |
| 云服务接入 | Tencent Cloud CLS SDK | 查询真实 CLS Topic 与日志 |
| 日志 | Loguru、Python logging | 主应用日志、MCP 工具调用日志 |
| 前端 | HTML、CSS、Vanilla JS、Marked、Highlight.js | 聊天界面、Markdown 渲染、代码高亮 |
| 基础设施 | Docker Compose | Milvus standalone 及其依赖服务 |

---

## 🗂️ 项目结构

```text
MyOnCallAgent/
├── app/                         # FastAPI 主应用
│   ├── main.py                  # 应用入口：路由注册、CORS、静态文件、生命周期管理
│   ├── config.py                # Pydantic Settings 配置中心
│   ├── api/                     # API 路由层
│   │   ├── chat.py              # 普通对话、流式对话、会话历史、清空会话
│   │   ├── aiops.py             # AIOps SSE 流式诊断接口
│   │   ├── file.py              # 文件上传、目录索引
│   │   └── health.py            # 服务健康检查
│   ├── agent/                   # Agent 能力层
│   │   ├── mcp_client.py        # MCP 客户端单例、工具重试拦截器
│   │   └── aiops/               # AIOps Plan-Execute-Replan 节点
│   │       ├── state.py         # LangGraph 状态定义
│   │       ├── planner.py       # 诊断计划生成
│   │       ├── executor.py      # 单步执行与工具调用
│   │       ├── replanner.py     # 重规划 / 结束判断 / 报告生成
│   │       └── utils.py         # 工具描述格式化
│   ├── core/                    # 核心基础设施封装
│   │   ├── llm_creator.py       # LLM 创建器
│   │   └── milvus_client.py     # Milvus 连接、Collection、索引管理
│   ├── services/                # 业务服务层
│   │   ├── rag_agent_service.py # RAG Agent 服务与会话记忆
│   │   ├── aiops_service.py     # LangGraph AIOps 工作流服务
│   │   ├── document_splitter_service.py
│   │   ├── vector_embedding_service.py
│   │   ├── vector_index_service.py
│   │   └── vector_store_manager.py
│   ├── tools/                   # Agent 本地工具
│   │   ├── knowledge_tool.py    # 知识库检索工具
│   │   └── time_tool.py         # 当前时间工具
│   ├── models/                  # Pydantic 请求 / 响应模型
│   └── utils/                   # 日志配置
├── mcp_servers/                 # 独立 MCP 工具服务
│   ├── cls_server.py            # 腾讯云 CLS Topic / 日志查询工具
│   ├── monitor_server.py        # 监控指标模拟工具
│   ├── requirements.txt         # MCP 服务依赖
│   └── README.md                # MCP 服务说明
├── static/                      # 静态前端
│   ├── index.html
│   ├── app.js
│   └── styles.css
├── aiops-docs/                  # 内置运维经验文档
├── uploads/                     # 用户上传文件目录
├── logs/                        # 应用运行日志
├── volumes/                     # Milvus / MinIO / etcd 持久化数据
├── vector-database.yml          # Milvus Docker Compose
├── .env.example                 # 环境变量示例
└── 使用指南.md                  # 原始使用说明
```

> 提醒：`logs/`、`uploads/`、`volumes/`、`.env` 通常不建议提交到公开仓库。上传 GitHub 前建议补充 `.gitignore` 并确认没有泄露真实密钥。

---

## 🧩 模块功能详解

### 1. FastAPI 应用入口

| 文件 | 功能 |
|---|---|
| `app/main.py` | 创建 FastAPI 应用，注册健康检查、对话、文件、AIOps 路由；挂载 `static/`；启动时连接 Milvus，关闭时释放连接。 |
| `app/config.py` | 使用 `pydantic-settings` 从 `.env` 读取应用、LLM、Embedding、Milvus、RAG、MCP 配置。 |
| `app/__init__.py` | 初始化应用包，同时触发日志配置加载。 |

### 2. API 路由层

| 模块 | 接口 | 说明 |
|---|---|---|
| `app/api/health.py` | `GET /health` | 检查主服务与 Milvus 连接状态。 |
| `app/api/chat.py` | `POST /api/chat` | 普通对话，一次性返回完整答案。 |
| `app/api/chat.py` | `POST /api/chat_stream` | SSE 流式对话，逐块返回回答内容。 |
| `app/api/chat.py` | `GET /api/chat/session/{session_id}` | 查询指定会话历史。 |
| `app/api/chat.py` | `POST /api/chat/clear` | 清空指定会话历史。 |
| `app/api/file.py` | `POST /api/upload` | 上传 `.txt` / `.md` 文件，并自动创建向量索引。 |
| `app/api/file.py` | `POST /api/index_directory` | 批量索引目录中的文档。 |
| `app/api/aiops.py` | `POST /api/aiops` | 启动 AIOps 智能诊断，以 SSE 形式返回计划、步骤、报告、完成或错误事件。 |

### 3. RAG 与知识库服务

| 模块 | 功能 | 关键点 |
|---|---|---|
| `document_splitter_service.py` | 文档切分 | Markdown 先按 `#` / `##` 标题切，再递归字符切分；普通文本直接递归切分；小片段会合并，减少碎片化。 |
| `vector_embedding_service.py` | Embedding | 封装 DashScope OpenAI 兼容接口，实现 LangChain `Embeddings` 标准。 |
| `vector_store_manager.py` | 向量库操作 | 使用 Milvus Collection `chat`，支持添加文档、按来源删除旧文档、相似度检索。 |
| `vector_index_service.py` | 索引编排 | 读取文件 → 删除旧索引 → 切分文档 → 写入 Milvus；支持单文件和目录批量索引。 |
| `tools/knowledge_tool.py` | 知识检索工具 | 封装为 LangChain Tool，供 RAG Agent 和 AIOps Planner 使用。 |

### 4. RAG Agent 对话服务

| 模块 | 功能 |
|---|---|
| `app/services/rag_agent_service.py` | 基于 LangChain `create_agent` 创建可调用工具的对话 Agent。 |
| 会话管理 | 使用 LangGraph `MemorySaver` 以 `thread_id=session_id` 区分会话上下文。 |
| 本地工具 | 默认注入 `retrieve_knowledge` 和 `get_current_time`。 |
| MCP 工具 | 初始化时通过 `get_mcp_client_with_retry()` 拉取 MCP 工具，与本地工具合并。 |
| 输出模式 | 支持非流式 `query()` 和流式 `query_stream()`。 |

### 5. AIOps 智能诊断服务

| 模块 | 角色 | 说明 |
|---|---|---|
| `app/services/aiops_service.py` | 工作流编排 | 使用 LangGraph `StateGraph` 串联 Planner、Executor、Replanner。 |
| `agent/aiops/state.py` | 状态定义 | 保存用户输入、剩余计划、已执行步骤、最终响应。 |
| `agent/aiops/planner.py` | 规划节点 | 先检索知识库经验，再结合可用工具生成可执行诊断计划。 |
| `agent/aiops/executor.py` | 执行节点 | 取出下一步计划，让 LLM 决策工具调用，并用 `ToolNode` 执行工具。 |
| `agent/aiops/replanner.py` | 重规划节点 | 判断继续、调整计划或生成最终报告；超过最大步骤数时强制收敛。 |
| `agent/aiops/utils.py` | 辅助工具 | 将工具名称、描述、参数格式化给 Planner / Replanner。 |

### 6. MCP 工具服务

| 服务 | 端口 | 工具 | 用途 |
|---|---:|---|---|
| `mcp_servers/cls_server.py` | `8003` | `get_current_timestamp`、`get_region_code_by_name`、`get_topic_info_by_name`、`search_topic_by_service_name`、`search_log` | 接入腾讯云 CLS，查询真实 Topic 与日志。 |
| `mcp_servers/monitor_server.py` | `8004` | `query_cpu_metrics`、`query_memory_metrics` | 提供 CPU / 内存监控数据，目前为本地模拟数据，便于演示和调试。 |
| `app/agent/mcp_client.py` | - | MCP Client + 重试拦截器 | 统一连接多个 MCP Server，工具失败时最多重试 3 次并返回结构化错误。 |

### 7. 前端交互层

| 文件 | 功能 |
|---|---|
| `static/index.html` | 单页聊天界面，包含侧边栏、历史对话、AI Ops 按钮、输入框、上传入口、模式切换。 |
| `static/app.js` | 前端核心逻辑：快速对话、流式对话、文件上传、AIOps SSE 解析、历史对话本地缓存。 |
| `static/styles.css` | 页面布局与聊天 UI 样式。 |

---

## 🔄 全部工作流梳理

### 工作流总览

```mermaid
flowchart TD
    U[用户 / Web UI] --> API[FastAPI API 层]
    API --> Chat[RAG 对话服务]
    API --> File[文件上传与索引服务]
    API --> AIOps[AIOps 诊断服务]
    API --> Health[健康检查]

    File --> Split[文档切分]
    Split --> Embed[DashScope Embedding]
    Embed --> Milvus[(Milvus Collection: chat)]

    Chat --> Tools[本地工具 + MCP 工具]
    Tools --> Milvus
    Tools --> MCP[MCP Servers]

    AIOps --> Planner[Planner]
    Planner --> Executor[Executor]
    Executor --> Replanner[Replanner]
    Replanner -->|继续| Executor
    Replanner -->|完成| Report[Markdown 诊断报告]

    MCP --> CLS[腾讯云 CLS]
    MCP --> Monitor[监控指标]
```

### 1. 应用启动工作流

| 步骤 | 动作 | 对应代码 |
|---:|---|---|
| 1 | 启动 FastAPI 应用 | `app/main.py` |
| 2 | 读取 `.env` 配置 | `app/config.py` |
| 3 | 注册 API 路由和静态资源 | `app/main.py` |
| 4 | 生命周期启动阶段连接 Milvus | `milvus_manager.connect()` |
| 5 | 若 Collection `chat` 不存在则创建 Schema 和 IVF_FLAT 索引 | `app/core/milvus_client.py` |
| 6 | 加载 Milvus Collection 到内存 | `MilvusClientManager._load_collection()` |
| 7 | 对外提供 Web UI 与 API 文档 | `/`、`/docs` |

### 2. 文件上传与知识库索引工作流

| 步骤 | 动作 | 说明 |
|---:|---|---|
| 1 | 用户在前端选择 `.txt` / `.md` 文件 | `static/app.js` |
| 2 | 前端调用 `POST /api/upload` | multipart 上传 |
| 3 | 后端校验文件名、扩展名、大小 | 仅支持 `txt`、`md`，最大 10MB |
| 4 | 文件保存到 `uploads/` | 同名文件会覆盖 |
| 5 | 删除该文件旧向量数据 | 通过 `metadata['source']` 删除 |
| 6 | 文档切分 | Markdown 标题切分 + 递归切分 + 小块合并 |
| 7 | 调用 DashScope Embedding | 默认维度 1024 |
| 8 | 写入 Milvus Collection `chat` | 保存 `content`、`vector`、`metadata` |
| 9 | 返回上传和索引结果 | 前端提示上传状态 |

### 3. 普通 RAG 对话工作流

| 步骤 | 动作 | 说明 |
|---:|---|---|
| 1 | 用户输入问题并选择“快速”模式 | Web UI |
| 2 | 前端调用 `POST /api/chat` | 请求字段支持 `Id`、`Question` |
| 3 | `RAGAgentService` 初始化 Agent | 首次请求时加载本地工具和 MCP 工具 |
| 4 | 注入系统提示词和用户问题 | 保持专业、基于事实、必要时调用工具 |
| 5 | Agent 判断是否调用知识库 / 时间 / MCP 工具 | LangChain 工具调用 |
| 6 | 使用 `session_id` 保存上下文 | `MemorySaver` + `thread_id` |
| 7 | 返回完整答案 | 前端渲染 Markdown |

### 4. 流式 RAG 对话工作流

| 步骤 | 动作 | 说明 |
|---:|---|---|
| 1 | 用户选择“流式”模式 | Web UI 模式选择 |
| 2 | 前端调用 `POST /api/chat_stream` | SSE 流式接口 |
| 3 | Agent 以 `stream_mode="messages"` 输出消息块 | 过滤 AI 消息和文本块 |
| 4 | 后端包装为 SSE `message` 事件 | 类型包括 `content`、`done`、`error` 等 |
| 5 | 前端逐块追加内容 | 实时显示回答 |
| 6 | 完成后保存到历史对话 | localStorage + 后端会话历史 |

### 5. AIOps 智能诊断工作流

| 阶段 | 节点 | 输入 | 输出 |
|---|---|---|---|
| 1. 触发 | `POST /api/aiops` | `session_id` | SSE 诊断流 |
| 2. 固定任务构造 | `AIOpsService.diagnose()` | 当前系统诊断模板 | 标准化诊断任务 |
| 3. 计划生成 | `planner` | 用户任务 + 知识库经验 + 工具清单 | 诊断步骤列表 |
| 4. 单步执行 | `executor` | 当前步骤 + 工具列表 | 步骤结果、工具原始返回 |
| 5. 状态评估 | `replanner` | 已执行步骤 + 剩余计划 | 继续、重规划或生成报告 |
| 6. 循环推进 | LangGraph 条件边 | `plan` / `response` | 有剩余计划则继续执行 |
| 7. 报告输出 | `replanner._generate_response()` | 压缩后的执行历史 | Markdown 告警分析报告 |
| 8. 前端展示 | `static/app.js` | SSE 事件 | 执行计划、步骤进度、最终报告 |

#### AIOps 事件类型

| 类型 | 含义 |
|---|---|
| `status` | 当前诊断阶段状态，例如“规划中”“执行中”“评估中”。 |
| `plan` | Planner 已生成诊断计划。 |
| `step_complete` | Executor 已完成一个步骤。 |
| `report` | Replanner 已生成最终报告。 |
| `complete` | 整个诊断流程结束。 |
| `error` | 诊断流程异常。 |

### 6. MCP 工具调用工作流

| 步骤 | 动作 | 说明 |
|---:|---|---|
| 1 | 启动 MCP Server | `cls_server.py`、`monitor_server.py` |
| 2 | 主应用读取 MCP 配置 | `config.mcp_servers` |
| 3 | `MultiServerMCPClient` 建立客户端 | 支持多个 Server |
| 4 | Agent 拉取 MCP 工具列表 | `await mcp_client.get_tools()` |
| 5 | LLM 生成工具调用 | 例如查询 CPU、搜索 CLS Topic |
| 6 | MCP 重试拦截器执行调用 | 失败后指数退避重试 |
| 7 | 工具返回结构化结果 | 给 Executor / Replanner / 最终报告使用 |

### 7. 健康检查工作流

| 步骤 | 动作 | 说明 |
|---:|---|---|
| 1 | 调用 `GET /health` | 不带 `/api` 前缀 |
| 2 | 返回服务名称、版本、基础状态 | 来自配置中心 |
| 3 | 检查 Milvus 连接 | `milvus_manager.health_check()` |
| 4 | Milvus 异常时返回 `503` | 便于部署探针发现不可用状态 |

---

## 🚀 快速开始

### 1. 环境要求

| 依赖 | 建议版本 | 说明 |
|---|---|---|
| Python | `3.10+` | 项目使用现代类型注解和异步能力。 |
| Docker / Docker Compose | 最新稳定版 | 启动 Milvus、etcd、MinIO、Attu。 |
| LLM API Key | OpenAI-compatible | 用于 LangChain ChatModel。 |
| DashScope API Key | 必需 | 用于 Embedding。 |
| 腾讯云 CLS 凭证 | 可选 | 只有接入真实 CLS 日志时需要。 |

### 2. 启动 Milvus

```powershell
docker compose -f vector-database.yml up -d
```

启动后可访问：

| 服务 | 地址 |
|---|---|
| Milvus | `localhost:19530` |
| Attu 控制台 | `http://localhost:8000` |
| MinIO API | `http://localhost:9000` |
| MinIO Console | `http://localhost:9001` |

### 3. 创建虚拟环境并安装依赖

当前仓库根目录没有提供统一的 `requirements.txt` / `pyproject.toml`。可以先按代码依赖安装：

```powershell
python -m venv .venv
.\.venv\Scripts\activate

pip install fastapi uvicorn python-multipart sse-starlette loguru pydantic pydantic-settings
pip install langchain langchain-core langgraph langchain-milvus langchain-text-splitters langchain-mcp-adapters
pip install pymilvus openai fastmcp python-dotenv tencentcloud-sdk-python
```

MCP 子目录也提供了独立依赖清单：

```powershell
pip install -r mcp_servers\requirements.txt
```

### 4. 配置环境变量

复制示例文件：

```powershell
copy .env.example .env
```

建议补充以下关键配置：

```env
# ===== 应用配置 =====
APP_NAME=SuperBizAgent
APP_VERSION=1.0.0
DEBUG=true
HOST=0.0.0.0
PORT=9900

# ===== LLM 配置（OpenAI 兼容）=====
LLM_API_KEY=your-llm-api-key
LLM_MODEL_ID=Qwen/Qwen3-8B
LLM_BASE_URL=https://api-inference.modelscope.cn/v1

# ===== DashScope Embedding 配置 =====
DASHSCOPE_API_KEY=your-dashscope-api-key
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DASHSCOPE_MODEL=text-embedding-v4
DASHSCOPE_DIMENSIONS=1024

# ===== Milvus 配置 =====
MILVUS_HOST=localhost
MILVUS_PORT=19530

# ===== MCP 配置 =====
ENABLE_MCP_CLS=true
ENABLE_MCP_MONITOR=true
MCP_CLS_URL=http://127.0.0.1:8003/mcp
MCP_MONITOR_URL=http://127.0.0.1:8004/mcp

# ===== 腾讯云 CLS（真实日志查询需要）=====
TENCENTCLOUD_SECRET_ID=your-secret-id
TENCENTCLOUD_SECRET_KEY=your-secret-key
TENCENTCLOUD_CLS_REGION=ap-chongqing
TENCENTCLOUD_CLS_ENDPOINT=cls.tencentcloudapi.com
```

如果服务名和 CLS `topicName` 不一致，可配置显式映射：

```env
TENCENTCLOUD_CLS_SERVICE_TOPIC_MAPPING={"data-sync-service":{"topic_id":"真实topic_id","topic_name":"真实topic_name","region_code":"ap-chongqing"}}
```

### 5. 启动 MCP 服务

打开两个独立终端：

```powershell
python mcp_servers\cls_server.py
```

```powershell
python mcp_servers\monitor_server.py
```

默认端口：

| 服务 | 地址 |
|---|---|
| CLS MCP | `http://127.0.0.1:8003/mcp` |
| Monitor MCP | `http://127.0.0.1:8004/mcp` |

### 6. 启动主应用

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 9900
```

访问：

| 页面 | 地址 |
|---|---|
| Web 聊天界面 | `http://localhost:9900` |
| Swagger API 文档 | `http://localhost:9900/docs` |
| 健康检查 | `http://localhost:9900/health` |

### 7. 初始化知识库

可以上传内置 `aiops-docs/` 中的经验文档：

```powershell
Get-ChildItem aiops-docs\*.md | ForEach-Object {
  curl.exe -X POST "http://localhost:9900/api/upload" `
    -F "file=@$($_.FullName)"
}
```

---

## 📡 API 使用示例

### 普通对话

```bash
curl -X POST "http://localhost:9900/api/chat" \
  -H "Content-Type: application/json" \
  -d '{"Id":"session-001","Question":"CPU 使用率过高时应该如何排查？"}'
```

### 流式对话

```bash
curl -X POST "http://localhost:9900/api/chat_stream" \
  -H "Content-Type: application/json" \
  -d '{"Id":"session-001","Question":"总结一下知识库里的磁盘告警处理流程"}' \
  --no-buffer
```

### 上传文件并索引

```bash
curl -X POST "http://localhost:9900/api/upload" \
  -F "file=@aiops-docs/cpu_high_usage.md"
```

### 批量索引目录

```bash
curl -X POST "http://localhost:9900/api/index_directory?directory_path=aiops-docs"
```

### AIOps 智能诊断

```bash
curl -X POST "http://localhost:9900/api/aiops" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"aiops-session-001"}' \
  --no-buffer
```

### 查询会话历史

```bash
curl "http://localhost:9900/api/chat/session/session-001"
```

### 清空会话

```bash
curl -X POST "http://localhost:9900/api/chat/clear" \
  -H "Content-Type: application/json" \
  -d '{"sessionId":"session-001"}'
```

---

## 🧠 内置知识库文档

`aiops-docs/` 中包含一组典型运维经验文档，可作为 RAG 和 AIOps 规划的初始知识：

| 文档 | 场景 |
|---|---|
| `cpu_high_usage.md` | CPU 使用率过高 |
| `memory_high_usage.md` | 内存使用率过高 |
| `disk_high_usage.md` | 磁盘空间 / IO 异常 |
| `service_unavailable.md` | 服务不可用 |
| `slow_response.md` | 接口响应慢 |

这些文档上传入库后，Planner 会优先参考相关经验来制定诊断计划，普通对话也可以基于这些文档回答排障问题。

---

## 🔐 配置与安全建议

| 项目 | 建议 |
|---|---|
| `.env` | 不要提交真实 API Key、腾讯云密钥、Topic 映射等敏感信息。 |
| `volumes/` | 属于 Milvus / MinIO / etcd 本地数据，通常不提交。 |
| `logs/` | 可能包含请求参数、工具调用摘要、错误堆栈，公开仓库中建议忽略。 |
| `uploads/` | 用户上传文档可能含业务内部知识，提交前需脱敏。 |
| CORS | 当前允许 `*`，生产环境建议限制为可信域名。 |
| MCP 工具 | 真实云 API 工具建议增加权限边界、超时、审计和只读保护。 |
| CLS 查询 | 已内置占位符 Topic 防呆，但仍建议在云侧配置最小权限账号。 |

---

## 🧪 调试与排障

| 问题 | 检查方式 | 处理建议 |
|---|---|---|
| Milvus 连接失败 | `docker ps`、`GET /health` | 确认 `milvus-standalone` 正常，端口 `19530` 未被占用。 |
| Embedding 初始化失败 | 查看 `DASHSCOPE_API_KEY` / `DASHSCOPE_BASE_URL` | 确认 API Key 有效、Base URL 为 OpenAI 兼容地址。 |
| 对话无响应 | 查看 `logs/app_YYYY-MM-DD.log` | 检查 LLM API Key、模型名、网络连通性。 |
| MCP 工具不可用 | 分别启动 `cls_server.py`、`monitor_server.py` | 确认 `MCP_CLS_URL` / `MCP_MONITOR_URL` 与端口一致。 |
| CLS 搜不到 Topic | 调用 `list_cls_topics` 或配置映射 | 服务名和 `topicName` 不一致时使用 `TENCENTCLOUD_CLS_SERVICE_TOPIC_MAPPING`。 |
| AIOps 过早生成报告 | 查看 Replanner 日志 | 确认工具返回中包含关键字段，如 `topic_id`、监控指标、日志证据。 |
| 文件上传成功但检索不到 | 检查索引日志和 Attu | 确认文档被切分并写入 Collection `chat`。 |

日志位置：

```text
logs/app_YYYY-MM-DD.log
```

---

## 🛣️ 后续可优化方向

| 方向 | 价值 |
|---|---|
| 增加根目录 `requirements.txt` 或 `pyproject.toml` | 降低新环境部署成本。 |
| 增加 `.gitignore` | 避免提交 `.env`、日志、上传文件、向量库数据。 |
| 接入真实监控系统 | 将 `monitor_server.py` 从模拟数据替换为 Prometheus、Grafana、云监控等。 |
| 增加鉴权与租户隔离 | 适合企业内部多团队使用。 |
| 增加持久化会话存储 | 当前 LangGraph `MemorySaver` 为内存级，服务重启后会话丢失。 |
| 增加评估集 | 对 RAG 命中率、诊断报告质量、工具调用成功率做自动评估。 |
| 增加 Dockerfile / Compose 全家桶 | 将主应用、MCP 服务、Milvus 一键编排。 |
| 优化前端 SSE 解析 | 可以统一事件协议，减少兼容分支。 |

---

## 📄 License

当前仓库未看到明确的开源许可证文件。上传 GitHub 前建议补充 `LICENSE`，例如 MIT、Apache-2.0 或公司内部协议。

---

## 🙌 致谢

这个项目把 RAG、LangGraph 工作流、MCP 工具协议和 AIOps 场景串成了一个完整闭环。它不仅能回答“文档里怎么说”，也能进一步走向“我现在应该怎么排障、用什么证据判断、最后给出什么处理建议”。
