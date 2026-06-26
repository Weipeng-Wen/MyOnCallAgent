"""RAG Agent服务 - 基于LangGraph的智能代理"""

from typing import Annotated, Dict, Any, AsyncGenerator, Sequence
from langchain.agents import create_agent
from langchain_core.messages import (  # 消息
    BaseMessage,  # 基础消息类
    SystemMessage,  # 系统消息类
    HumanMessage,  # 人类消息类
    RemoveMessage,  # 移除消息类
)
from langgraph.checkpoint.memory import MemorySaver  # 内存级别的检查点保存器
from langgraph.graph.message import REMOVE_ALL_MESSAGES, add_messages  # 追加信息和移除信息
from loguru import logger  # 日志打印
from typing_extensions import TypedDict  # 状态字典
from pydantic import SecretStr  # 安全类型（用于传递API Key等敏感信息）
from langchain_core.runnables import RunnableConfig  # 传递配置信息的包裹
from app.core.llm_creator import LLMCreator  # 大语言模型创建器

from app.config import config
from app.tools import retrieve_knowledge, get_current_time  # 工具
from app.agent.mcp_client import get_mcp_client_with_retry


class AgentState(TypedDict):
    """RAG Agent状态字典"""
    messages: Annotated[Sequence[BaseMessage], add_messages]  # 消息列表


def trim_messages_middleware(state: AgentState) -> dict[str, Any] | None:
    """
    修剪历史消息，只保留最近几条消息以适应上下文窗口

    策略：
    - 保留第一条系统消息（System Message）
    - 保留最近的6条消息（3轮对话）
    - 当消息少于等于7条的时候，不做修剪

    Args: state Agent状态

    Returns: 包含修剪后的消息的字典，如果无需修剪则返回None
    """

    messages = state["messages"]

    # 如果消息数量较少，无需修剪
    if len(messages) <= 7:
        return None

    # 提取第一条系统消息
    first_msg = messages[0]

    # 保留最近的6条消息
    recent_msgs = messages[-6:] if len(messages) % 2 ==0 else messages[-7:]  # 可以优化

    # 构建新的消息列表
    new_messages = [first_msg] + list(recent_msgs)

    logger.debug(f"修剪消息: 原始消息数={len(messages)}, 修剪后消息数={len(new_messages)}")

    # 返回修剪后的消息列表，使用RemoveMessage 清楚原有消息，并添加新的消息
    return {
        "messages": [
            RemoveMessage(content=REMOVE_ALL_MESSAGES),  # 移除所有原有消息
            *new_messages  # 添加修剪后的消息
        ]
    }


class RAGAgentService:
    """RAG Agent服务类"""

    def __init__(self, streaming: bool = True):
        """
        初始化 RAG Agent服务

        Args: streaming - 是否启用流式输出, 默认为True
        """

        self.model_name = config.rag_model  # 使用的RAG模型名称
        self.streaming = streaming  # 是否启用流式输出
        self.system_prompt = self._build_system_prompt()  # 构建系统提示

        # 初始化大语言模型
        self.model = LLMCreator.create_llm(
            model=self.model_name,
            streaming=self.streaming,
            api_key=SecretStr(config.llm_api_key),
            temperature=0.7,
        )

        # 定义基础工具
        self.tools = [retrieve_knowledge, get_current_time]

        # MCP客户端，用于与MCP服务交互
        self.mcp_tools: list = []

        # 创建内存检查点（用于会话管理）
        self.checkpointer = MemorySaver()

        # Agent初始化
        self.agent = None
        self._agent_initialized = False  # 标记Agent是否已初始化

        logger.info(f"RAG Agent服务初始化完成，模型: {self.model_name}, 流式输出: {self.streaming}")

    async def initialize_agent(self):
        """异步初始化Agent（包括MCP工具和Agent创建）"""

        if self._agent_initialized:
            logger.warning("Agent已初始化，跳过重复初始化")
            return

        # 使用全局MCP客户端管理器（带重试拦截器）
        mcp_client = await get_mcp_client_with_retry()

        # 获取MCP工具
        self.mcp_tools = await mcp_client.get_tools()
        logger.info(f"已加载 {len(self.mcp_tools)} 个MCP工具")

        # 合并所有工具
        all_tools = self.tools + self.mcp_tools

        # 创建Agent
        self.agent = create_agent(
            self.model,
            tools = all_tools,
            checkpointer=self.checkpointer
        )

        self._agent_initialized = True
        logger.info("RAG Agent初始化完成")

        if all_tools:
            tool_names = [tool.name if hasattr(tool, 'name') else str(tool) for tool in all_tools]
            logger.info(f"已加载工具: {', '.join(tool_names)}")
        
    
    def _build_system_prompt(self) -> str:
        """
        构建系统提示信息

        Returns: 系统提示字符串
        
        """

        from textwrap import dedent  # 用于格式化多行字符串

        return dedent("""
            你是一个专业的AI助手，能够使用多种工具来帮助用户解决问题。

            工作原则:
            1. 理解用户需求，选择合适的工具来完成任务
            2. 当需要获取实时信息或专业知识时，主动使用相关工具
            3. 基于工具返回的结果提供准确、专业的回答
            4. 如果工具无法提供足够信息，请诚实地告知用户

            回答要求:
            - 保持友好、专业的语气
            - 回答简洁明了，重点突出
            - 基于事实，不编造信息
            - 如有不确定的地方，明确说明

            请根据用户的问题，灵活使用可用工具，提供高质量的帮助。
        """).strip()
    

    async def query(self, question: str, session_id: str) -> str:
        """
        非流式处理用户问题

        Args: question - 用户问题, session_id - 会话ID

        Returns: str - Agent的回答
        """

        try:
            # 初始化Agent（如果尚未初始化）
            await self.initialize_agent()

            logger.info(f"[会话{session_id}] RAG Agent 收到查询（非流式）: {question}")

            # 构建消息列表（系统提示+用户提问）
            messages = [
                SystemMessage(content=self.system_prompt),
                HumanMessage(content=question)
            ]

            # 构建Agent输入
            agent_input : Dict[str, Any] = {"messages": messages}

            # 配置thread_id
            config_dict: RunnableConfig = {
                "configurable": {
                    "thread_id": session_id
                }
            }

            result = await self.agent.ainvoke(
                input=agent_input,
                config=config_dict
            )

            # 提取最终答案
            messages_result = result.get("messages", [])
            if messages_result:
                last_message = messages_result[-1]
                answer = last_message.content if hasattr(last_message, 'content') else str(last_message)

                # 记录工具调用
                if hasattr(last_message, "tool_calls") and last_message.tool_calls:
                    tool_names = [tc.get("name", "unknown") for tc in last_message.tool_calls]
                    logger.info(f"[会话{session_id}] 工具调用: {', '.join(tool_names)}")
                
                logger.info(f"[会话{session_id}] RAG Agent 查询完成")
                return answer
            
            logger.warning(f"[会话{session_id}] RAG Agent 查询完成，但未生成回答")
            return "抱歉，未能生成有效回答。"

        except Exception as e:
            logger.error(f"[会话{session_id}] 处理问题时发生错误: {e}")
            raise

    async def query_stream(self, question: str, session_id: str) -> AsyncGenerator[Dict[str, Any], None]:
        """
        流式处理用户问题

        Args: question - 用户问题, session_id - 会话ID

        Yields: 异步生成器，逐步返回Agent的回答片段
        """

        try:
            # 初始化Agent（如果尚未初始化）
            await self.initialize_agent()

            logger.info(f"[会话{session_id}] RAG Agent 收到查询（流式）: {question}")

            # 构建消息列表（系统提示+用户提问）
            messages = [
                SystemMessage(content=self.system_prompt),
                HumanMessage(content=question)
            ]

            # 构建Agent输入
            agent_input : Dict[str, Any] = {"messages": messages}

            # 配置thread_id
            config_dict: RunnableConfig = {
                "configurable": {
                    "thread_id": session_id
                }
            }

            # 异步迭代Agent的流式输出
            async for token, metadata in self.agent.astream(input=agent_input, config=config_dict, stream_mode="messages"):
                """
                加了stream_mode="messages"后，每生成一个token就会返回一个消息对象，而不是单纯的文本片段
                """

                # 判断消息发送的节点以及消息的类型
                node_name = metadata.get("langgraph_node", "unknown") if isinstance(metadata, dict) else "unknown"
                message_type = type(token).__name__

                # 只处理AI消息和AI消息块，忽略其他类型的消息
                if message_type in ("AIMessage", "AIMessageChunk"):
                    # 提取消息内容
                    content_blocks = getattr(token, "content_blocks", None)
                    
                    # 如果消息内容是文本块，则逐个返回文本块
                    if content_blocks and isinstance(content_blocks, list):
                        for block in content_blocks:
                            if isinstance(block, dict) and block.get("type") == "text":
                                text_content = block.get("text", "")
                                if text_content:
                                    yield {
                                        "type": "content",
                                        "data": text_content,
                                        "node": node_name
                                    }

            logger.info(f"[会话{session_id}] RAG Agent 流式查询完成")
            yield {"type": "complete"}

        except Exception as e:
            logger.error(f"[会话{session_id}] 流式处理问题时发生错误: {e}")
            yield {"type": "error", "data": str(e)}
            raise
    

    def get_session_history(self, session_id: str) -> list:
        """
        获取指定会话的历史消息

        Args: session_id - 会话ID

        Returns: list[BaseMessage] - 历史消息列表
        """

        try:
            # 使用checkpointer获取历史消息
            config: RunnableConfig = {
                "configurable": {
                    "thread_id": session_id
                }
            }

            # 获取该thread的最新检查点
            checkpoint_tuple = self.checkpointer.get(config=config)

            if not checkpoint_tuple:
                logger.info(f"[会话{session_id}] 无历史消息")
                return []
            
            # checkpoint_tuple是一个元组，包含检查点的内容和元数据
            if hasattr(checkpoint_tuple, "checkpoint"):
                checkpoint_data = checkpoint_tuple.checkpoint
            else:
                # 如果是普通元组，第一个元素是checkpoint
                checkpoint_data = checkpoint_tuple[0] if checkpoint_tuple else {}
            
            # 从检查点中提取消息
            messages = checkpoint_data.get("channel_values", {}).get("messages", [])

            # 转换为前端需要的格式
            history = []
            for msg in messages:
                if isinstance(msg, SystemMessage):
                    continue  # 系统消息不返回给前端
                
                role = "user" if isinstance(msg, HumanMessage) else "assistant"
                content = msg.content if hasattr(msg, "content") else str(msg)

                # 提取时间戳
                timestamp = getattr(msg, "timestamp", None)
                if timestamp:
                    history.append({
                        "role": role,
                        "content": content,
                        "timestamp": timestamp
                    })
                else:
                    from datetime import datetime
                    history.append({
                        "role": role,
                        "content": content,
                        "timestamp": datetime.now().isoformat()
                    })
            
            logger.info(f"[会话{session_id}] 获取历史消息成功，共 {len(history)} 条消息")
            return history      

        except Exception as e:
            logger.error(f"[会话{session_id}] 获取历史消息失败: {e}")
            return []


    def clear_session(self, session_id: str) -> bool:
        """
        清除指定会话的历史消息

        Args: session_id - 会话ID

        Returns: bool - 是否清除成功
        """

        try:
            # 使用checkpointer清除该会话的历史消息
            self.checkpointer.delete_thread(thread_id=session_id)
            logger.info(f"[会话{session_id}] 历史消息已清除")
            return True

        except Exception as e:
            logger.error(f"[会话{session_id}] 清除历史消息失败: {e}")
            return False
        
    
    async def cleanup(self):
        """
        清理资源，关闭Agent和MCP客户端
        """

        try:
            logger.info("正在清理RAG Agent资源...")
            logger.info("RAG Agent资源清理完成")

        except Exception as e:
            logger.error(f"清理RAG Agent资源时发生错误: {e}")

# 全局单例
rag_agent_service = RAGAgentService(streaming=True)