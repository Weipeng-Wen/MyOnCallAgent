"""向量索引服务模块 - 提供向量索引的创建、查询和管理功能"""

from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any
from loguru import logger

from app.services.document_splitter_service import document_splitter_service
from app.services.vector_store_manager import vector_store_manager


class IndexingResult:
    """向量索引结果类"""

    def __init__(self):
        self.success: bool = False  # 索引是否成功
        self.directory_path = ""  # 索引目录路径
        self.total_files = 0  # 总文件数
        self.success_count = 0  # 成功索引的文件数
        self.failed_count = 0  # 索引失败的文件数
        self.start_time: Optional[datetime] = None  # 索引开始时间
        self.end_time: Optional[datetime] = None  # 索引结束时间
        self.error_message = ""  # 错误信息
        self.failed_files: Dict[str, str] = {}  # 失败文件及其错误信息
    
    def increment_success_count(self):
        """增加成功索引的文件数"""
        self.success_count += 1
    
    def increment_failed_count(self):
        """增加索引失败的文件数"""
        self.failed_count += 1
    
    def add_failed_file(self, file_path: str, error_message: str):
        """添加索引失败的文件及其错误信息"""
        self.failed_files[file_path] = error_message
    
    def get_duration_ms(self) -> int:
        """获取索引耗时（毫秒）"""
        if self.start_time and self.end_time:
            return int((self.end_time - self.start_time).total_seconds() * 1000)
        return 0

    def to_dict(self) -> Dict[str, Any]:
        """将索引结果转换为字典"""
        return {
            "success": self.success,
            "directory_path": self.directory_path,
            "total_files": self.total_files,
            "success_count": self.success_count,
            "failed_count": self.failed_count,
            "duration_ms": self.get_duration_ms(),
            "error_message": self.error_message,
            "failed_files": self.failed_files
        }


class VectorIndexService:
    """向量索引服务类"""

    def __init__(self):
        """初始化向量索引服务"""
        self.upload_path = "./uploads"  # 上传文件的默认路径
        logger.info(f"向量索引服务初始化完成，上传路径: {self.upload_path}")
    
    def index_directory(self, directory_path: Optional[str] = None) -> IndexingResult:
        """
        对指定目录下的文件进行向量索引

        Args:
            directory_path (Optional[str]): 需要索引的目录路径，默认为 None，表示使用默认上传路径

        Returns:
            IndexingResult: 索引结果对象
        """
        result = IndexingResult()
        result.start_time = datetime.now()

        try:
            # 使用指定目录或默认上传目录
            target_path = directory_path if directory_path else self.upload_path
            dir_path = Path(target_path).resolve()

            # 如果目标目录不存在或不是一个目录，抛出异常
            if not dir_path.exists() or not dir_path.is_dir():
                raise ValueError(f"指定的目录路径无效: {target_path}")

            # 设置索引的目录路径
            result.directory_path = str(dir_path)

            # 获取所有支持的文件
            files = list(dir_path.glob("*.txt")) + list(dir_path.glob("*.md"))

            # 如果没有找到文件，记录警告并且返回结果
            if not files:
                logger.warning(f"目录 '{target_path}' 中没有找到支持的文件")
                result.total_files = 0
                result.success = True  # 没有文件也算成功
                result.end_time = datetime.now()
                return result
            
            # 记录总文件数
            result.total_files = len(files)
            logger.info(f"开始索引目录 '{target_path}' 下的 {result.total_files} 个文件")

            # 遍历并索引每个文件
            for file_path in files:
                try:
                    self.index_single_file(str(file_path))
                    result.increment_success_count()
                    logger.info(f"√ 成功索引文件: {file_path.name}")
                except Exception as e:
                    result.increment_failed_count()
                    result.add_failed_file(str(file_path), str(e))
                    logger.error(f"× 索引文件失败: {file_path.name}, 错误信息: {e}")
            
            # 判断索引结果是否成功（没有失败的文件）
            result.success = result.failed_count == 0
            result.end_time = datetime.now()

            logger.info(
                f"目录索引完成：总数={result.total_files}, "
                f"成功={result.success_count}, 失败={result.failed_count}"
            )

            return result

        except Exception as e:
            logger.error(f"索引目录 '{directory_path}' 失败: {e}")
            result.success = False
            result.error_message = str(e)
            result.end_time = datetime.now()
            return result
    
    def index_single_file(self, file_path: str):
        """
        对单个文件进行向量索引

        Args: file_path (str): 需要索引的文件路径

        Retures: ValueError-文件不存在时抛出, RuntimeError-索引失败时抛出
        """
        
        # 验证文件路径是否合法
        path = Path(file_path).resolve()
        if not path.exists() or not path.is_file():
            raise ValueError(f"指定的文件路径无效: {file_path}")
        
        logger.info(f"开始索引文件: {path}")

        try:
            # 1. 读取文件内容
            content = path.read_text(encoding="utf-8")
            logger.info(f"读取文件：{path}, 内容长度：{len(content)} 字符")

            # 2. 删除该文件的旧数据（如果存在）
            normalized_path = path.as_posix()  # 将路径转换为 POSIX 风格
            vector_store_manager.delete_by_source(normalized_path)

            # 3. 使用新的文档分割器
            documents = document_splitter_service.split_document(content, normalized_path)
            logger.info(f"文档分割完成：{file_path}, 分割后的文档数量：{len(documents)}")

            # 4. 添加文档到向量存储
            if documents:
                vector_store_manager.add_documents(documents)
                logger.info(f"成功将 {len(documents)} 个文档添加到向量存储")
            else:
                logger.warning(f"文件内容为空或无法分割: {file_path}")

        except Exception as e:
            logger.error(f"索引文件 '{file_path}' 失败: {e}")
            raise RuntimeError(f"索引文件失败: {e}") from e


# 全局单例
vector_index_service = VectorIndexService()