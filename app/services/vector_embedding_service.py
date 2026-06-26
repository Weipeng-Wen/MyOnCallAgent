"""向量嵌入服务模块 - 基于LangChain Embedding的向量嵌入服务"""

from typing import List
from langchain_core.embeddings import Embeddings  # LangChain的Embedding类
from openai import OpenAI
from loguru import logger
from app.config import config  # 配置文件


class DashScopeEmbeddings(Embeddings):
    """
    阿里云DashScope Text Embedding服务的向量嵌入类(OpenAI 兼容模式)

    实现LangChain标准Embedding接口:
    - embed_documents(texts: List[str]) -> List[List[float]]: 批量嵌入文档
    - embed_query(text: str) -> List[float]: 嵌入单个查询
    """

    def __init__(self, api_key: str, base_url: str, model: str = "text-embedding-v4", dimensions: int = 1024):
        """
        初始化DashScopeEmbeddings实例

        :param api_key: DashScope API Key
        :param base_url: API 基础 URL
        :param model: 使用的模型名称，默认"text-embedding-v4"
        :param dimensions: 向量维度，默认1024
        """

        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.dimensions = dimensions

        if not api_key or api_key == "your-api-key-here":
            raise ValueError("请在配置文件中设置有效的DashScope API Key")
        
        self.client = OpenAI(
            api_key = self.api_key,
            base_url = self.base_url
        )

        # 打印信息
        masked_key = self._make_api_key(self.api_key)  # 隐藏API Key的中间部分
        logger.info(
            f"DashScope Embeddings服务已初始化，模型: {self.model}, 向量维度: {self.dimensions}, API Key: {masked_key}"
        )
    

    @staticmethod  # @staticmethod 表示这个方法虽然放在类里组织代码，但是本质上就是一个普通函数，跟类和实例没有任何关系（不用self)
    def _make_api_key(api_key: str) -> str:
        """掩码 API Key，隐藏中间部分"""
        if len(api_key) > 8:
            return f"{api_key[:4]}****{api_key[-4:]}"
        return "****"

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        批量嵌入文档列表（用LangChain标准接口）

        Args: texts (List[str]): 文本列表
        
        Returns: List[List[float]]: 嵌入向量列表
        """

        if not texts:
            return []
        
        try:
            logger.info(f"正在嵌入文档列表，数量: {len(texts)}")

            # 批量调用 API
            response = self.client.embeddings.create(
                model=self.model,
                input=texts,
                dimensions=self.dimensions,
                encoding_format="float"  # 指定返回的向量格式为浮点数
            )

            embeddings = [item.embedding for item in response.data]
            logger.info(f"文档嵌入完成，向量维度为: {len(embeddings[0]) if embeddings else 0}")

            return embeddings
        
        except Exception as e:
            logger.error(f"嵌入文档时发生错误: {e}")
            raise RuntimeError(f"嵌入文档时发生错误: {e}")
        
    
    def embed_query(self, text: str) -> List[float]:
        """
        嵌入单个查询文本

        Args: text (str): 查询文本

        Returns: List[float]: 嵌入向量
        """

        if not text or not text.strip():
            raise ValueError("查询文本不能为空或仅包含空白字符")
        
        try:
            logger.info(f"正在嵌入查询文本: {text}")

            response = self.client.embeddings.create(
                model=self.model,
                input=text,
                dimensions=self.dimensions,
                encoding_format="float"  # 指定返回的向量格式为浮点数
            )

            embedding = response.data[0].embedding
            logger.info(f"查询嵌入完成，向量维度为: {len(embedding)}")

            return embedding
        
        except Exception as e:
            logger.error(f"嵌入查询时发生错误: {e}")
            raise RuntimeError(f"嵌入查询时发生错误: {e}")


# 全局单例
vector_embedding_service = DashScopeEmbeddings(
    api_key=config.dashscope_api_key,
    base_url=config.dashscope_base_url,
    model=config.dashscope_embedding_model,
    dimensions=config.dashscope_embedding_dimensions
)