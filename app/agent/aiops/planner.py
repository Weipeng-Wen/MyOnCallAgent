"""Planner节点 - 制定执行计划"""

from textwrap import dedent
from typing import Any, Dict, List
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field
from loguru import logger

from app.config import config
from app.core.llm_creator import LLMCreator  # 大语言模型创建器
from app.tools import get_current_time, retrieve_knowledge
from app.agent.mcp_client import get_mcp_client_with_retry
from .state import PlanExecuteState
from .utils import format_tools_description


class Plan(BaseModel):
    """计划的输出格式"""
    steps: List[str] = Field(
        description="完成任务所需的不同步骤。这些步骤应该按顺序执行，每一步都建立在前一步的基础上。"
    )


# Planner 提示词
planner_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            dedent("""
                作为一个专家级别的规划者，你需要将复杂的任务分解为可执行的步骤。

                可用工具列表（用于制定计划时参考）：

                {tools_description}

                注意：你的职责是制定计划，实际的工具调用由 Executor 负责执行。

                {experience_context}

                对于给定的任务，请创建一个简单的、逐步的计划来完成它。计划应该：
                - 将任务分解为逻辑上独立的步骤
                - 每个步骤应该明确使用哪些工具(如果需要工具的话)来获取信息, 最好能同时提供工具执行所需要的参数
                - 步骤之间应该有清晰的依赖关系
                - 步骤描述要具体、可操作
                - **如果有相关经验文档，请参考其中的方法和步骤制定计划**
                - **严禁编造工具参数**：不要使用 your-topic-id、示例时间戳、占位符服务名等模板值
                - 如果需要查询腾讯云 CLS 日志，必须先规划调用 search_topic_by_service_name 或 get_topic_info_by_name 获取真实 topic_id
                - 只有已经获得真实 topic_id 后，才能规划调用 search_log；时间范围应优先使用 get_current_timestamp 计算最近时间窗口

                示例输入："分析当前系统的性能问题"
                示例输出（假设有对应工具）：
                步骤1: 使用 get_metrics 工具收集系统的 CPU 和内存使用情况
                步骤2: 使用 query_logs 工具检查最近的错误日志
                步骤3: 使用 query_database 工具分析慢查询日志
                步骤4: 综合以上信息生成性能分析报告
            """).strip(),
        ),
        ("placeholder", "{messages}"),  # placeholder用于动态插入用户输入
    ]
)


async def planner(state: PlanExecuteState) -> Dict[str, Any]:
    """
    Planner节点 - 制定执行计划

    流程：
    - 1. 先查询内部文档，获取相关经验和最佳实践
    - 2. 基于经验文档和可用工具制定执行计划
    """

    logger.info("Planner节点 - 制定执行计划")

    input_text = state.get("input", "")
    logger.info(f"用户输入: {input_text}")

    try:
        # 步骤1: 查询内部文档，获取相关经验和最佳实践
        logger.info("步骤1: 查询内部文档，获取相关经验和最佳实践")
        experience_docs = ""
        try:
            # retrieve_knowledge获取相关经验文档
            # ainvoke() 只返回content(字符串)，不是元组
            context_str = await retrieve_knowledge.ainvoke({"query": input_text})
            if context_str and context_str.strip():
                experience_docs = context_str
                logger.info("成功获取相关经验文档")
            else:
                logger.info("未获取到相关经验文档")
        except Exception as e:
            logger.warning(f"查询内部文档失败: {e}")
        

        # 步骤2: 获取可用工具列表
        local_tools = [
            get_current_time,
            retrieve_knowledge,
        ]

        mcp_client = await get_mcp_client_with_retry()
        mcp_tools = await mcp_client.get_tools()
        # mcp_tools = []  # 假设没有MCP工具可用

        all_tools = local_tools + mcp_tools
        logger.info(f"可用工具列表: 本地工具({len(local_tools)}), MCP工具({len(mcp_tools)})")

        tools_description = format_tools_description(all_tools)


        # 步骤3: 格式化经验文档内容
        if experience_docs:
            experience_context = dedent(f"""
                ## 相关经验文档

                以下是从知识库中检索到的相关经验和最佳实践，请参考这些经验制定执行计划：
                {experience_docs}
                ---
            """).strip()
        else:
            experience_context = ""

        
        # 步骤4: 创建LLM并生成计划
        model = LLMCreator.create_llm(
            model = config.llm_model_id,
            api_key = config.llm_api_key,
            temperature = 0,
        )

        planner_chain = planner_prompt | model.with_structured_output(Plan)

        # 调用LLM生成计划
        plan_result = await planner_chain.ainvoke({
            "messages": [("user", input_text)],
            "tools_description": tools_description,
            "experience_context": experience_context,
        })

        # 提取步骤列表
        if isinstance(plan_result, Plan):
            plan_steps = plan_result.steps
        else:
            # 如果返回的不是Plan实例，尝试从字典中获取steps
            plan_steps = plan_result.get("steps", [])
        
        logger.info(f"生成的计划步骤数量: {len(plan_steps)}")
        for i, step in enumerate(plan_steps, start=1):
            logger.info(f"步骤{i}: {step}")
        
        return {"plan": plan_steps,}

    except Exception as e:
        logger.error(f"生成计划失败: {e}", exc_info=True)
        # 返回一个默认计划
        return {
            "plan": [
                "收集相关信息",
                "分析数据",
                "生成报告"
            ]
        }
