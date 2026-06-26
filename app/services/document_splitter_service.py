"""文档分割服务模块 - 基于LangChain的智能文档分割"""

"""
MarkdownHeaderTextSplitter中
  - .split_text(): 方法会将文档按标题分割成多个片段, 每个片段是一个Document对象。

RecursiveCharacterTextSplitter中
  - .split_text(): 方法会将文档按字符分割成多个片段, 但是每个片段是一个字符串List(str), 而不是Document对象。
  - .create_documents(): 方法会将字符串List(str)转换成Document对象List(Document), 并且可以添加元数据(metadata)。
  - .split_documents(): 方法会将原本是Document的对象继续分割, 每个片段是一个新Document对象，并且集成元数据。

"""

from pathlib import Path
from typing import List
from langchain_core.documents import Document  # Document对象
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter  # MD文本分割器和递归字符文本分割器
from loguru import logger  # 日志打印
from app.config import config  # 配置文件


class DocumentSplitterService:
    """初始化文档分割服务"""

    def __init__(self):
        self.chunk_size = config.chunk_max_size  # 文档分块最大长度
        self.chunk_overlap = config.chunk_overlap  # 文档分块重叠长度

        # 初始化Markdown分割器，按标题分割文档
        self.markdown_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "h1"),
                ("##", "h2"),  # 用两级标签就够了，h3以上的标签太细了，容易导致分块过小
            ],
            strip_headers=True,  # 去掉分块前的标题
        )

        # 初始化递归字符分割器，按字符分割文档
        self.recursive_splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            length_function=len,  # 使用len函数计算文本长度
            is_separator_regex=False,  # 不使用正则表达式作为分隔符
        ) 

        logger.info(
            f"文档分割服务初始化完成，chunk_size={self.chunk_size}, "
            f"chunk_overlap={self.chunk_overlap}, "
            f"overlap={self.chunk_overlap}"
        )
    

    # 分割Markdown文档
    def split_markdown(self, content: str, file_path: str = "")-> List[Document]:
        """
        分割Markdown文档，先按标题分割，再按字符分割，最后合并小片段

        Args: content: 文档内容, file_path: 文档路径(用于元数据)

        Return: List[Document] 分割后的文档列表
        """
        if not content or not content.strip():
            logger.warning(f"Markdown文档内容为空，无法分割，file_path={file_path}")
            return []

        try:
            # 第一阶段：按标题切分(分割出来就是document对象了，不需要再转换了)
            md_docs = self.markdown_splitter.split_text(content)

            # 第二阶段：按字符切分
            docs_after_split = self.recursive_splitter.split_documents(md_docs)

            # 第三阶段：合并小片段
            final_docs = self._merge_small_chunks(docs_after_split, min_size=300)

            for doc in final_docs:
                doc.metadata["source"] = file_path  # 添加文档路径到元数据
                doc.metadata["extension"] = ".md"  # 添加文件扩展名到元数据
                doc.metadata["file_name"] = Path(file_path).name  # 添加文件名到元数据

            logger.info(f"Markdown文档分割完成, 分割成了{len(final_docs)} 个片段")
            return final_docs

        except Exception as e:
            logger.error(f"Markdown文档分割失败, error={str(e)}")
            raise  # raise会抛出异常


    # 分割普通文档
    def split_text(self, content: str, file_path: str = "") -> List[Document]:
        """
        分割普通文档，按字符分割，最后合并小片段

        Args: content: 文档内容, file_path: 文档路径(用于元数据)

        Return: List[Document] 分割后的文档列表
        """
        if not content or not content.strip():
            logger.warning(f"普通文档内容为空，无法分割，file_path={file_path}")
            return []

        try:
            # 按字符切分
            docs = self.recursive_splitter.create_documents(
                texts = [content],
                metadatas=[
                    {
                        "source": file_path,
                        "extension": Path(file_path).suffix,
                        "file_name": Path(file_path).name,
                    }
                ]
            )

            # 合并小片段
            final_docs = self._merge_small_chunks(docs, min_size=300)

            logger.info(f"普通文档分割完成, 分割成了{len(final_docs)} 个片段")
            return final_docs

        except Exception as e:
            logger.error(f"普通文档分割失败, error={str(e)}")
            raise  # raise会抛出异常


    # 合并小片段
    def _merge_small_chunks(self, documents: List[Document], min_size: int = 300) -> List[Document]:
        """
        合并小片段，避免分块过小，影响检索效果

        Args: documents: 文档列表, min_size: 最小片段长度

        Return: List[Document] 合并后的文档列表
        """

        if not documents:
            return []

        merged_docs = []
        current_doc = None

        for doc in documents:
            doc_size = len(doc.page_content)

            if current_doc is None:
                # 第一个文档
                current_doc = doc
            elif doc_size < min_size and (len(current_doc.page_content) + doc_size) < self.chunk_size:
                # 如果当前片段长度小于最小长度，则合并到当前片段
                current_doc.page_content += "\n\n" + doc.page_content
            else:
                merged_docs.append(current_doc)
                current_doc = doc

        # 添加最后一个片段
        if current_doc is not None:
            merged_docs.append(current_doc)

        return merged_docs
    

    # 智能选择分割器
    def split_document(self, content: str, file_path: str = "") -> List[Document]:
        """
        智能选择分割器，先按标题分割，再按字符分割，最后合并小片段

        Args: content: 文档内容, file_path: 文档路径(用于元数据)

        Return: List[Document] 分割后的文档列表
        """

        # 如果是Markdown文档，则使用Markdown分割器
        if file_path.endswith(".md"):
            return self.split_markdown(content, file_path)
        else:
            return self.split_text(content, file_path)
        

# 全局单例
document_splitter_service = DocumentSplitterService()