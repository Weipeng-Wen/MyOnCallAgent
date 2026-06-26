"""
FastAPI 应用入口
主应用程序，配置路由、中间件、静态文件等
"""

from fastapi import FastAPI  # FastAPI框架
from fastapi.middleware.cors import CORSMiddleware  # 允许跨域请求的中间件
from fastapi.staticfiles import StaticFiles  # 用于挂载静态文件的类
from fastapi.responses import FileResponse  # 用于返回文件响应的类
from contextlib import asynccontextmanager  # 上下文管理器，用于管理应用生命周期
import os  # 操作系统相关模块

from app.config import config  # 配置文件
from loguru import logger  # 日志打印


from app.api import chat, health, file, aiops
from app.core.milvus_client import milvus_manager  # Milvus客户端管理器


@asynccontextmanager
async def lifespan(app: FastAPI):  
    """
    应用生命周期管理
    在启动和关闭时执行特定操作，只能有一个主生命周期管理器
    """
    # 启动时执行
    logger.info("=" * 60)
    logger.info(f"🚀 {config.app_name} v{config.app_version} 启动中...")
    logger.info(f"📝 环境: {'开发' if config.debug else '生产'}")
    logger.info(f"🌐 监听地址: http://{config.host}:{config.port}")
    logger.info(f"📚 API 文档: http://{config.host}:{config.port}/docs")
    
    # 连接 Milvus
    logger.info("🔌 正在连接 Milvus...")
    milvus_manager.connect()
    logger.info("✅ Milvus 连接成功")
    
    logger.info("=" * 60)
    
    yield  # 用yield分割生命周期，yield之前是启动逻辑，之后是关闭逻辑（异步）
    
    # 关闭时执行
    logger.info("🔌 正在关闭 Milvus 连接...")
    milvus_manager.close()

    logger.info(f"👋 {config.app_name} 关闭")


# 创建 FastAPI 应用
app = FastAPI(
    title=config.app_name,  # 应用名称
    version=config.app_version,  # 应用版本
    description="基于 LangChain 的智能oncall运维系统",  # 应用描述
    lifespan=lifespan  # 应用生命周期管理
)

# 配置 CORS，跨域资源共享，允许指定前端访问API
# 如果没有这段代码，运行在localhost:8080的前端无法访问运行在localhost:9900的后端API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应该限制具体域名，一般用"*"号表示允许所有域名访问
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(health.router, tags=["健康检查"])
app.include_router(chat.router, prefix="/api", tags=["对话"])
app.include_router(file.router, prefix="/api", tags=["文件管理"])
app.include_router(aiops.router, prefix="/api", tags=["AIOps智能运维"])

# 挂载静态文件
static_dir = "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# 主路由，返回首页或API信息
@app.get("/")
async def root():
    """返回首页"""
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)  # 渲染首页
    return {
        "message": f"Welcome to {config.app_name} API",
        "version": config.app_version,
        "docs": "/docs"
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host=config.host,
        port=config.port,
        reload=config.debug,
        log_level="info"
    )
