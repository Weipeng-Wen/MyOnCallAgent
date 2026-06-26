"""服务层模块"""

"""
1. document_splitter_service.py - 文档分块服务：负责把TXT/Markdown按不同规则切分成小块

2. vector_embedding_service.py - 向量嵌入服务：负责将文本转换为向量表示

3. vector_store_manager.py - 向量存储管理器：负责把切块好的文本块变成向量，然后存入到Milvus数据库里

4. vector_index_service.py - 向量索引服务：负责从本地文件夹拿文件，然后指挥上面三个车间协同工作，完成知识入库

5. vector_search_service.py - 向量搜索服务：负责拿着用户问题，去数据库找相关知识


工作流1：把本地文件存入知识库（建库）

起点: vector_index_service.py被触发, 读取文件。
第一步: document_splitter_service.py把文件切分成小块。
第二步: 把分块好的List[Document]丢给vector_store_manager.py
第三步: vector_store_manager.py在存入数据之前, 会自动暗中调用vector_embedding_service.py把文本块变成向量。
最终: 通过底层的milvus_client把向量存入Milvus数据库。


工作流2：用户发起提问找答案（检索）

起点: vector_search_service.py收到用户的问题文本
第一步: 调用vector_embedding_service.py把问题文本变成向量
第二步: 拿着算好的向量，找底层的milvus_manager.get_collection()
第三步: 在数据库里执行collection.search, 找最相关的向量块
最终: 把结果打包成SearchResult返回给前端或者大模型
"""
