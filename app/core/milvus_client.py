"""
创建Milvus向量数据库

围绕着建立Milvus连接、创建集合、索引和加载集合的功能，提供了一个完整的Milvus客户端管理器
"""

from loguru import logger  # 日志记录
from app.config import config  # 配置文件
from pymilvus import (
    Collection,  # 向量集合（表）
    CollectionSchema,  # 集合模式（表结构蓝图）
    DataType,  # 定义数据的类型
    FieldSchema,  # 字段模式（列）
    MilvusClient,  # Milvus客户端
    connections,  # 连接管理器
    utility,  # 工具箱
    MilvusException  # Milvus异常类
)


class MilvusClientManager:
    """Milvus客户端管理器"""

    # 常量定义
    COLLECTION_NAME: str = "chat"  # 集合名称（表名）
    VECTOR_DIM: int = 1024  # 向量字段维度
    ID_MAX_LENGTH: int = 100  # 主键ID最大长度
    CONTENT_MAX_LENGTH: int = 8000  # 内容字段最大长度
    DEFAULT_SHARD_NUMBER: int = 2  # 默认分片数

    def __init__(self) -> None:
        """初始化 Milvus 客户端管理器"""
        self._client: MilvusClient | None = None
        self._collection: Collection | None = None

    def connect(self) -> MilvusClient:
        """
        连接到 Milvus 服务器并初始化 collection

        Returns: MilvusClient: Milvus 客户端实例
        Raises: RuntimeError: 连接或初始化失败时抛出
        """
        try:
            logger.info(f"正在连接到 Milvus: {config.milvus_host}:{config.milvus_port}")

            # 建立连接
            connections.connect(
                alias="default",  # 为当前数据库连接设置别名，方便后续引用
                host=config.milvus_host,  # 服务器地址
                port=str(config.milvus_port),  # 端口号
                timeout=config.milvus_timeout / 1000,  # 超时时间转换为秒
            )

            # 创建Milvus客户端
            uri = f"http://{config.milvus_host}:{config.milvus_port}"
            self._client = MilvusClient(uri=uri)

            logger.info("成功连接到 Milvus")

            # 检查并创建 collection (如果数据库不存在，则创建)
            if not self._collection_exists():
                logger.info(f"collection '{self.COLLECTION_NAME}' 不存在，正在创建...")
                self._create_collection()
                logger.info(f"成功创建 collection '{self.COLLECTION_NAME}'")
            else:
                logger.info(f"collection '{self.COLLECTION_NAME}' 已存在")
                self._collection = Collection(self.COLLECTION_NAME)
                
                # 检查向量维度是否匹配
                schema = self._collection.schema  # 加载表蓝图
                vector_field = None  # 向量字段
                existing_dim = None  # 向量字段维度
                for field in schema.fields:
                    # 遍历字段，找到向量字段
                    if field.name == "vector":
                        vector_field = field
                        break
                
                # 如果找到了向量字段，检查维度是否匹配（避免因配置变更导致的维度不一致问题）
                if vector_field and hasattr(vector_field, 'params') and 'dim' in vector_field.params:
                    # pymilvus会把表蓝图中的非基础的附加配置打包到params字典中，虽然在蓝图没有显示表现
                    existing_dim = vector_field.params['dim']
                    if existing_dim != self.VECTOR_DIM:
                        logger.warning(
                            f"检测到向量维度不匹配！当前 collection 维度: {existing_dim}, 配置维度: {self.VECTOR_DIM}"
                        )
                        logger.info(f"正在删除旧 collection '{self.COLLECTION_NAME}'...")
                        _ = utility.drop_collection(self.COLLECTION_NAME)
                        logger.info(f"正在重新创建 collection '{self.COLLECTION_NAME}'...")
                        self._create_collection()
                        logger.info(f"成功重新创建 collection，维度: {self.VECTOR_DIM}")
                    else:
                        logger.info(f"向量维度匹配: {self.VECTOR_DIM}")

            # 加载 collection
            self._load_collection()

            return self._client
        
        # 异常操作
        except MilvusException as e:
            logger.error(f"Milvus 操作失败: {e}")
            self.close()
            raise RuntimeError(f"Milvus 操作失败: {e}") from e
        except ConnectionError as e:
            logger.error(f"连接 Milvus 失败: {e}")
            self.close()
            raise RuntimeError(f"连接 Milvus 失败: {e}") from e
        except Exception as e:
            logger.error(f"连接 Milvus 失败: {e}")
            self.close()
            raise RuntimeError(f"连接 Milvus 失败: {e}") from e
    

    def _collection_exists(self) -> bool:
        """检查 collection 是否存在"""
        result = utility.has_collection(self.COLLECTION_NAME)
        return bool(result)


    def _create_collection(self) -> None:
        """创建 collection"""
        # 定义字段
        fields = [
            FieldSchema(
                name="id",
                dtype=DataType.VARCHAR,
                max_length=self.ID_MAX_LENGTH,
                is_primary=True,
            ),
            FieldSchema(
                name="vector",
                dtype=DataType.FLOAT_VECTOR,  # 向量字段类型
                dim=self.VECTOR_DIM,
            ),
            FieldSchema(
                name="content",
                dtype=DataType.VARCHAR,
                max_length=self.CONTENT_MAX_LENGTH,
            ),
            FieldSchema(
                name="metadata",
                dtype=DataType.JSON,
            ),
        ]

        # 创建表蓝图 schema
        schema = CollectionSchema(
            fields=fields,
            description="Business knowledge collection",
            enable_dynamic_field=False,  # 是否开启动态字段，关闭后只能使用预定义字段
        )

        # 创建表 collection
        self._collection = Collection(
            name=self.COLLECTION_NAME,
            schema=schema,
            num_shards=self.DEFAULT_SHARD_NUMBER,  # 设置数据分片数量，将表的数据分成多个分片存储，提高查询效率
        )

        # 创建索引
        self._create_index()
    

    def _create_index(self) -> None:
        """为向量字段vector创建索引"""
        if self._collection is None:
            raise RuntimeError("Collection 未初始化")

        index_params = {
            "metric_type": "L2",  # 欧氏距离
            "index_type": "IVF_FLAT",  # 倒排文件索引
            "params": {"nlist": 128},  # 倒排文件的分桶数量，nlist越大，查询精度越高，但查询速度可能会变慢
        }

        _ = self._collection.create_index(
            field_name="vector",
            index_params=index_params,
        )

        logger.info("成功为 vector 字段创建索引")


    def _load_collection(self) -> None:
        """加载表 collection 到内存"""
  
        if self._collection is None:
            self._collection = Collection(self.COLLECTION_NAME)

        # 检查 collection 是否已加载
        try:
            load_state = utility.load_state(self.COLLECTION_NAME)  # load_state返回字符串或枚举，如 "Loaded" 或 "NotLoad"
            state_name = getattr(load_state, "name", str(load_state))
            if state_name != "Loaded":
                self._collection.load()
                logger.info(f"成功加载 collection '{self.COLLECTION_NAME}'")
            else:
                logger.info(f"Collection '{self.COLLECTION_NAME}' 已加载")
        except AttributeError:
            # 直接尝试加载，捕获 "already loaded" 异常（兼容不同版本）
            try:
                self._collection.load()
                logger.info(f"成功加载 collection '{self.COLLECTION_NAME}'")
            except MilvusException as e:
                error_msg = str(e).lower()
                if "already loaded" in error_msg or "loaded" in error_msg:
                    logger.info(f"Collection '{self.COLLECTION_NAME}' 已加载")
                else:
                    raise
        except Exception as e:
            logger.error(f"加载 collection 失败: {e}")
            raise
    

    def get_collection(self) -> Collection:
        """
        获取 collection 实例

        Returns:Collection: collection 实例
        Raises:RuntimeError: collection 未初始化时抛出
        """
        if self._collection is None:
            raise RuntimeError("Collection 未初始化，请先调用 connect()")
        return self._collection

    def health_check(self) -> bool:
        """
        健康检查

        Returns:bool: True 表示健康，False 表示异常
        """
        try:
            if self._client is None:
                return False

            # 尝试列出 connections
            _ = connections.list_connections()
            return True

        except (MilvusException, ConnectionError) as e:
            logger.error(f"Milvus 健康检查失败: {e}")
            return False
        except Exception as e:
            logger.error(f"Milvus 健康检查失败: {e}")
            return False

    def close(self) -> None:
        """关闭连接"""
        errors = []
        
        try:
            if self._collection is not None:  # 先释放表collection，再断开连接
                self._collection.release()
                self._collection = None
        except Exception as e:
            errors.append(f"释放 collection 失败: {e}")

        try:
            if connections.has_connection("default"):  # 断开连接
                connections.disconnect("default")
        except Exception as e:
            errors.append(f"断开连接失败: {e}")

        self._client = None
        
        if errors:
            error_msg = "; ".join(errors)
            logger.error(f"关闭 Milvus 连接时出现错误: {error_msg}")
        else:
            logger.info("已关闭 Milvus 连接")

    def __enter__(self) -> "MilvusClientManager":
        """上下文管理器入口"""
        _ = self.connect()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object
    ) -> None:
        """上下文管理器退出"""
        self.close()


# 全局单例
milvus_manager = MilvusClientManager()