"""向量存储管理器 - 封装Milvus VectorStore的操作"""

from typing import List
from langchain_core.documents import Document
from langchain_milvus import Milvus
from loguru import logger
from app.config import config
from app.services.vector_embedding_service import vector_embedding_service
from app.core.milvus_client import milvus_manager


# 统一使用“chat”作为表Collection名称，便于管理和维护
COLLECTION_NAME = "chat"


class VectorStoreManager:
    """向量存储管理器"""

    def __init__(self):
        """初始化向量存储管理器"""
        self.vector_store = None
        self.collection_name = COLLECTION_NAME
    
    # 连接到Milvus并初始化向量存储
    def _initialize_vector_store(self):
        """初始化向量存储"""
        
        if self.vector_store is not None:
            return # 已经初始化过，无需重复初始化
        
        try:
            connection_args = {
                "uri": f"http://{config.milvus_host}:{config.milvus_port}",
            }

            self.vector_store = Milvus(
                embedding_function=vector_embedding_service,  # 使用DashScope Embeddings作为向量嵌入函数
                collection_name=self.collection_name,  # 使用统一的Collection名称
                connection_args=connection_args,  # Milvus连接参数
                auto_id=False,  # 使用自定义ID
                drop_old=False,  # 如果集合已存在，不删除旧集合
                text_field="content",  # 文本内容存储到Content字段
                vector_field="vector",  # 向量存储到Embedding字段
                primary_field="id",  # 主键字段
                metadata_field="metadata",  # 元数据字段
            )

            logger.info(
                f"成功连接到Milvus并初始化向量存储，Collection名称: {self.collection_name}, "
                f"collection: {self.vector_store.collection_name}, "
            )
        
        except Exception as e:
            logger.error(f"向量数据库初始化失败: {e}")
            raise
    
    def add_documents(self, documents: List[Document]) -> List[str]:
        """
        将文档列表添加到向量存储中

        Args: documents (List[Document]): 文档列表，每个文档包含文本内容和元数据

        Returns: List[str]: 添加成功的文档ID列表
        """
        if self.vector_store is None:
            self._initialize_vector_store()  # 初始化向量存储

        try:
            import time
            import uuid
            start_time = time.time()

            # 为每个文档生成唯一ID
            ids = [str(uuid.uuid4()) for _ in documents]

            # LangChain Milvus的add_documents方法会自动调用embedding_function进行向量嵌入，并进行批量处理

            result_ids = self.vector_store.add_documents(documents, ids=ids)  # 添加文档到向量存储
            
            elapsed_time = time.time() - start_time
            logger.info(f"成功添加 {len(ids)} 个文档到向量存储，耗时: {elapsed_time:.2f} 秒")

            return result_ids
        
        except Exception as e:
            logger.error(f"添加文档到向量存储失败: {e}")
            raise
    
    def delete_by_source(self, file_path: str) -> int:
        """
        删除指定文件的所有文档

        Args: file_path (str): 文件路径

        Returns: int: 删除的文档数量
        """

        try:
            # 使用milvus_manager获取已连接的Collection对象
            collection = milvus_manager.get_collection()

            # 构建删除表达式
            expr = f"metadata['source'] == '{file_path}'"  

            # 执行删除操作
            result = collection.delete(expr)
            deleted_count = getattr(result, "deleted_count", 0)  # 获取删除的文档数量

            logger.info(f"成功删除 {deleted_count} 个文档，源文件路径: {file_path}")
            return deleted_count
        
        except Exception as e:
            logger.error(f"根据源文件路径删除文档失败: {e}")
            raise
    
    def get_vector_store(self) -> Milvus:
        """
        获取向量存储实例

        Returns: Milvus: 向量存储实例
        """
        if self.vector_store is None:
            self._initialize_vector_store()  # 初始化向量存储

        return self.vector_store
    
    def similarity_search(self, query: str, top_k: int = 3) -> List[Document]:
        """
        执行相似度搜索，返回与查询最相似的文档列表

        Args:
            query (str): 查询文本
            top_k (int): 返回的最相似文档数量，默认值为3

        Returns:
            List[Document]: 与查询最相似的文档列表
        """
        if self.vector_store is None:
            self._initialize_vector_store()  # 初始化向量存储

        try:
            docs = self.vector_store.similarity_search(query, k=top_k)  # 执行相似度搜索
            logger.info(f"成功执行相似度搜索，查询: '{query}', 返回文档数量: {len(docs)}")
            return docs
        
        except Exception as e:
            logger.error(f"执行相似度搜索失败: {e}")
            return []

# 全局单例
vector_store_manager = VectorStoreManager()