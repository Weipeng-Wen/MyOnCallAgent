# MCP Servers

为 AIOps 智能诊断提供日志查询和监控数据工具。

## 📚 服务列表

### CLS Server (`cls_server.py`)
**日志查询服务** - 端口 8003

**核心工具：**
- `get_current_timestamp` - 获取当前时间戳
- `list_cls_topics` - 列出真实 CLS 日志主题
- `search_topic_by_service_name` - 根据服务名搜索日志主题
- `get_topic_info_by_name` - 查询日志主题
- `search_log` - 日志搜索

### Monitor Server (`monitor_server.py`)
**监控数据服务** - 端口 8004

**核心工具：**
- `query_cpu_metrics` - CPU 使用率查询
- `query_memory_metrics` - 内存使用查询
- `query_process_list` - 进程列表
- `search_historical_tickets` - 历史工单查询
- `get_service_info` / `list_all_services` - 服务信息

## 🚀 快速开始

### 安装依赖
```bash
pip install -r mcp_servers/requirements.txt
```

### 配置腾讯云 CLS

在项目根目录创建 `.env` 文件，可参考 `.env.example`：

```env
TENCENTCLOUD_SECRET_ID=your-secret-id
TENCENTCLOUD_SECRET_KEY=your-secret-key
TENCENTCLOUD_CLS_REGION=ap-chongqing
```

如果服务名和 CLS `topicName` 不一致，可以显式配置映射：

```env
TENCENTCLOUD_CLS_SERVICE_TOPIC_MAPPING={"data-sync-service":{"topic_id":"your-real-topic-id","topic_name":"your-real-topic-name","region_code":"ap-chongqing"}}
```

### 启动服务

**方式一：使用 Makefile（推荐）**
```bash
make mcp-start   # 启动所有 MCP 服务
make mcp-stop    # 停止所有 MCP 服务
make mcp-status  # 查看服务状态
```

**方式二：手动启动**
```bash
python mcp_servers/cls_server.py
python mcp_servers/monitor_server.py
```

## 💡 使用示例

### AIOps 诊断场景

```
用户: data-sync-service 出现告警，请排查

Agent 自动执行:
1. list_all_services() → 查看所有服务状态
2. get_service_info("data-sync-service") → 获取服务详情
3. query_cpu_metrics("data-sync-service") → CPU 趋势分析
4. search_topic_by_service_name("data-sync-service") → 查找服务对应的 CLS Topic
5. search_log(topic_id="真实topic_id", query="level:ERROR") → 错误日志
6. search_historical_tickets(service_name="data-sync-service") → 历史工单
7. 综合分析 → 生成诊断报告和修复建议
```

### 工具参数示例

**查询 CPU 指标：**
```python
query_cpu_metrics(
    service_name="data-sync-service",
    start_time="2024-02-14 02:00:00",
    interval="1m"
)
```

**列出真实 CLS Topic：**
```python
list_cls_topics(
    region_code="ap-chongqing",
    keyword="sync",
    limit=20
)
```

**根据服务名搜索 Topic：**
```python
search_topic_by_service_name(
    service_name="data-sync-service",
    region_code="ap-chongqing",
    fuzzy=True
)
```

**搜索错误日志：**
```python
search_log(
    topic_id="真实topic_id",
    start_time=当前毫秒时间戳 - 15 * 60 * 1000,
    end_time=当前毫秒时间戳,
    query="level:ERROR",
    limit=100,
    region_code="ap-chongqing"
)
```

**搜索历史工单：**
```python
search_historical_tickets(
    service_name="data-sync-service",
    issue_type="cpu",
    limit=10
)
```

## 🔧 高级配置

### 接入真实 API

`cls_server.py` 已接入腾讯云 CLS 真实 API。注意：`search_log`
必须使用真实 `topic_id`，不能使用 `your-topic-id` 这类占位符。

如果 `search_topic_by_service_name("data-sync-service")` 返回 0 条，说明
当前地域的 CLS `topicName` 里不包含该服务名，或当前地域没有 Topic。
此时请先调用 `list_cls_topics(region_code="ap-chongqing")` 查看真实主题，
再配置 `TENCENTCLOUD_CLS_SERVICE_TOPIC_MAPPING`。

腾讯云控制台显示的“重庆”地域对应 `ap-chongqing`，可直接验证：

```python
list_cls_topics(
    region_code="ap-chongqing",
    limit=20
)
```

**其他监控系统：**
- Prometheus
- Grafana
- 云监控（腾讯云/阿里云/AWS）
- 自建监控平台

### 自定义数据源

监控服务仍可继续使用模拟数据，或替换为 Prometheus、Grafana、云监控等真实数据源。

## 📚 参考资料

- [FastMCP 文档](https://github.com/jlowin/fastmcp)
- [MCP 协议](https://modelcontextprotocol.io/)
- [LangGraph 文档](https://langchain-ai.github.io/langgraph/)
- [主项目 README](../README.md)

---

**注意**: 不要把真实 `TENCENTCLOUD_SECRET_ID` / `TENCENTCLOUD_SECRET_KEY` 提交到仓库。
