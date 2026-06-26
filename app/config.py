"""配置管理模块

使用 Pydantic Settings 实现类型安全的配置管理
"""

from typing import Dict, Any
from pydantic_settings import BaseSettings, SettingsConfigDict


# BaseSettings是Pydantic提供的用于配置管理的基类，支持从环境变量、文件等多种来源加载配置
class Settings(BaseSettings):
    """应用配置"""

    # 通过SettingsConfigDict，从指定的环境文件加载配置，并设置相关选项
    model_config = SettingsConfigDict(
        env_file=".env",  # 从.env文件加载环境变量
        env_file_encoding="utf-8",  # 环境文件编码
        case_sensitive=False,  # 忽略大小写
        extra="ignore",  # 没有定义的环境变量直接忽略
    )

    # 应用配置  
    app_name: str = "SuperBizAgent"  # 应用名称
    app_version: str = "1.0.0"  # 应用版本
    debug: bool = False  # 是否启用调试模式
    host: str = "0.0.0.0"  # 主机IP地址
    port: int = 9900  # 端口地址

    # 大语言模型配置
    llm_api_key: str = model_config.get("LLM_API_KEY", "")  # 大语言模型 API Key
    llm_model_id: str = model_config.get("LLM_MODEL_ID", "Qwen/Qwen3-8B")  # 大语言模型 ID
    llm_base_url: str = model_config.get("LLM_BASE_URL", "https://api-inference.modelscope.cn/v1")  # 大语言模型 API 地址

    # DashScope Embedding 配置
    dashscope_api_key: str = model_config.get("DASHSCOPE_API_KEY", "")  # DashScope API Key
    dashscope_base_url: str = model_config.get("DASHSCOPE_BASE_URL", "")  # DashScope API 基础 URL
    dashscope_embedding_model: str = model_config.get("DASHSCOPE_MODEL", "text-embedding-v4")  # v4 支持多种维度（默认 1024）
    dashscope_embedding_dimensions: int = model_config.get("DASHSCOPE_DIMENSIONS", 1024)  # DashScope Embedding 向量维度

    # Milvus 配置
    milvus_host: str = "localhost"
    milvus_port: int = 19530
    milvus_timeout: int = 10000  # 毫秒

    # RAG 配置
    rag_top_k: int = 3
    rag_model: str = "Qwen/Qwen3-8B"  # 使用快速响应模型，不带扩展思考

    # 文档分块配置
    chunk_max_size: int = 1000
    chunk_overlap: int = 100

    # MCP 服务配置
    # 注意：这里是 langchain-mcp-adapters 的客户端配置格式；
    # Python FastMCP 服务端仍使用 streamable-http 启动。
    enable_mcp_cls: bool = True
    enable_mcp_monitor: bool = True
    mcp_cls_transport: str = "streamable_http"
    mcp_cls_url: str = "http://127.0.0.1:8003/mcp"
    mcp_monitor_transport: str = "streamable_http"
    mcp_monitor_url: str = "http://127.0.0.1:8004/mcp"

    @property
    def mcp_servers(self) -> Dict[str, Dict[str, Any]]:
        """获取完整的 MCP 服务器配置"""
        servers: Dict[str, Dict[str, Any]] = {}

        if self.enable_mcp_cls:
            servers["cls"] = {
                "transport": self.mcp_cls_transport,
                "url": self.mcp_cls_url,
            }

        if self.enable_mcp_monitor:
            servers["monitor"] = {
                "transport": self.mcp_monitor_transport,
                "url": self.mcp_monitor_url,
            }

        return servers


# 全局配置实例
config = Settings()
