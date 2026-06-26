"""Executor节点 - 执行计划中的每个步骤"""

from typing import Any, Dict
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.prebuilt import ToolNode
from loguru import logger

from app.config import config
from app.core.llm_creator import LLMCreator  # 大语言模型创建器
from app.tools import get_current_time, retrieve_knowledge
from app.agent.mcp_client import get_mcp_client_with_retry
from .state import PlanExecuteState


def _format_tool_outputs(tool_messages: Dict[str, Any]) -> str:
    """保留工具原始返回，避免后续 RePlanner 丢失 topic_id 等关键字段。"""
    messages = tool_messages.get("messages", [])
    outputs = []
    for message in messages:
        name = getattr(message, "name", None) or "tool"
        content = getattr(message, "content", "")
        if content:
            outputs.append(f"### {name}\n{content}")
    return "\n\n".join(outputs)


async def executor(state: PlanExecuteState) -> Dict[str, Any]:
    """
    执行节点: 执行计划中的下一个步骤

    使用LangGraph的ToolNode自动处理工具调用
    """

    logger.info("Executor节点 - 执行计划中的下一个步骤")

    plan = state.get("plan", [])

    # 如果计划为空，不执行
    if not plan:
        logger.info("计划为空，没有步骤需要执行")
        return {}
    
    # 取出第一个步骤
    task = plan[0]
    logger.info(f"当前执行步骤: {task}")

    try:
        # 获取本地工具
        local_tools = [
            get_current_time,
            retrieve_knowledge,
        ]

        mcp_client = await get_mcp_client_with_retry()
        mcp_tools = await mcp_client.get_tools()
        # mcp_tools = []  # 假设没有MCP工具可用

        all_tools = local_tools + mcp_tools
        logger.info(f"可用工具列表: 本地工具({len(local_tools)}), MCP工具({len(mcp_tools)})")

        # 创建LLM实例
        model = LLMCreator.create_llm(
            model = config.llm_model_id,
            api_key = config.llm_api_key,
            temperature = 0,
        )

        model_with_tools = model.bind_tools(all_tools)

        # 创建工具节点（自动执行工具调用）
        tool_node = ToolNode(all_tools)

        # 构建消息（只包含当前步骤，避免原始任务干扰）
        messages = [
            SystemMessage(content="""你是一个能力强大的助手，负责执行具体的任务步骤。

你可以使用各种工具来完成任务。对于每个步骤：
1. 理解步骤的目标
2. 选择合适的工具，如果已经指定了工具，则使用指定的工具
3. 调用工具获取信息
4. 返回执行结果

注意：
- 如果工具调用失败，请说明失败原因
- 不要编造数据，只返回实际获取的信息
- 严禁使用 your-topic-id、<your-topic-id>、{topic_id}、示例时间戳等占位符参数调用工具
- 查询腾讯云 CLS 日志时，必须先用 search_topic_by_service_name 或 get_topic_info_by_name 获取真实 topic_id；如果当前步骤没有服务名、主题名或真实 topic_id，请直接说明缺少必要信息
- 调用 search_log 前，必须确认 topic_id 来自工具返回或用户明确提供；查询“最近”日志时，优先调用 get_current_timestamp 生成当前毫秒时间戳
- 执行结果要清晰、准确
- 专注于当前步骤，不要考虑其他任务"""),
            HumanMessage(content=f"请执行以下任务: {task}")
        ]

        # 第一步：LLM决定是否调用工具
        llm_response = await model_with_tools.ainvoke(messages)
        logger.info(f"LLM响应类型: {type(llm_response)}")

        # 第二步：ToolNode处理工具调用
        if hasattr(llm_response, "tool_calls") and llm_response.tool_calls:
            logger.info(f"检测到{len(llm_response.tool_calls)}个工具调用请求")
            
            messages.append(llm_response)  # 将LLM响应添加到消息中
            tool_messages = await tool_node.ainvoke({"messages": messages})
            raw_tool_output = _format_tool_outputs(tool_messages)

            # 第三步：LLM处理工具调用结果
            messages.extend(tool_messages["messages"])
            final_response = await model_with_tools.ainvoke(messages)
            result = final_response.content if hasattr(final_response, "content") else str(final_response)
            if raw_tool_output:
                result = f"{result}\n\n工具原始返回:\n{raw_tool_output}"
        else:
            logger.info("未检测到工具调用请求，直接返回LLM响应")
            result = llm_response.content if hasattr(llm_response, "content") else str(llm_response)
        
        logger.info(f"步骤执行完成,结果长度: {len(result)}")

        return {
            "plan": plan[1:],  # 移除已执行的步骤
            "past_steps": [(task, result)],  # 记录已执行的步骤和结果
        }
    
    except Exception as e:
        logger.error(f"执行步骤失败: {e}", exc_info=True)
        return {
            "plan": plan[1:],  # 移除已执行的步骤
            "past_steps": [(task, f"执行失败: {str(e)}")],  # 记录失败信息
        }

