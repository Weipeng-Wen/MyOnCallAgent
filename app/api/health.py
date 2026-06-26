"""健康检查接口"""

from typing import Any  # 类型库
from fastapi import APIRouter  # 路由分组器
from fastapi.responses import JSONResponse  # 定义接口返回给前端的数据格式
from app.config import config  # 导入应用的配置信息
from app.core.milvus_client import milvus_manager  # 导入Milvus客户端管理器
from loguru import logger  # 日志记录

router = APIRouter()


@router.get("/health")
async def health_check():
    
    """健康检查接口
    检查服务状态和向量数据库连接状态
    
    Returns: JSONResponse: 健康检查结果
    """
    # 检查服务基本状态字典
    health_data: dict[str, Any] = {
        "service": config.app_name,
        "version": config.app_version,
        "status": "healthy"
    }
    
    # 检查Milvus的连接状态
    try:
        milvus_healthy = milvus_manager.health_check()  # 检查向量数据库是否连接，返回True或False
        milvus_status: str = "connected" if milvus_healthy else "disconnected"
        milvus_message: str = "Milvus 连接正常" if milvus_healthy else "Milvus 连接异常"
        health_data["milvus"] = {
            "status": milvus_status,
            "message": milvus_message
        }
    except Exception as e:
        logger.warning(f"Milvus 健康检查失败: {e}")
        health_data["milvus"] = {
            "status": "error",
            "message": f"Milvus 检查失败: {str(e)}"
        }
    
    # 判断整体健康状态
    overall_status = "healthy"
    status_code = 200
    
    # 如果Milvus不可用，服务不可用，则返回 503
    if health_data["milvus"]["status"] != "connected":
        overall_status = "unhealthy"
        status_code = 503
        health_data["error"] = "向量数据库不可用"
    
    health_data["status"] = overall_status
    
    return JSONResponse(
        status_code=status_code,
        content={
            "code": status_code,
            "message": "服务运行正常" if overall_status == "healthy" else "服务不可用",
            "data": health_data
        }
    )