"""RePlanner节点: 重新规划或生成最终响应"""

import re
from textwrap import dedent
from typing import Any, Dict, List
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field
from loguru import logger

from app.config import config
from app.core.llm_creator import LLMCreator  # 大语言模型创建器
from app.tools import get_current_time, retrieve_knowledge
from app.agent.mcp_client import get_mcp_client_with_retry
from .state import PlanExecuteState
from .utils import format_tools_description


class Response(BaseModel):
    """最终响应的输出格式"""
    response: str = Field(
        description="最终响应或报告，基于已执行的步骤和收集到的信息生成。"
    )

class Act(BaseModel):
    """重新规划的输出格式"""
    action: str = Field(
        description="""下一步的行动，必须是以下三种之一：
        - 'continue': 当前计划合理，继续执行下一个步骤
        - 'replan': 当前计划需要调整，提供新的步骤列表
        - 'respond': 计划已完成且信息充足，生成最终响应"""
    )
    # action 为 'replan' 时，新的步骤列表（会替换当前剩余计划）
    new_steps: List[str] = Field(
        default_factory=list,
        description="新的步骤列表（如果 action 是 'replan'，这些步骤会替换剩余计划）"
    )


# Replanner 提示词
replanner_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            dedent("""
                作为一个重新规划专家，你需要根据已执行的步骤决定下一步行动。

                可用工具列表（用于制定计划时参考）：

                {tools_description}

                注意：你的职责是制定或调整计划，实际的工具调用由 Executor 负责执行。

                你有三个选择（按优先级排序）：

                **1. 'respond' - 信息充足，立即生成最终响应** 【最高优先级】
                   - 使用场景：当前信息已经足够回答用户问题
                   - 决策标准：
                     * 已执行步骤 >= 3 且获取了关键信息
                     * 或者已执行步骤 >= 5（无论结果如何）
                     * 或者当前信息完全满足任务需求
                   - ⚠️ 不要等到"完美"才响应，"足够好"就应该立即 respond

                **2. 'continue' - 当前计划合理，继续执行** 【次优先级】
                   - 使用场景：剩余计划合理且必要
                   - 决策标准：剩余步骤确实能提供关键信息
                   - ⚠️ 如果剩余步骤不是"必需"的，应选择 respond

                **3. 'replan' - 当前计划有严重问题** 【最低优先级，谨慎使用】
                   - 使用场景：原计划明显错误或遗漏关键步骤
                   - ⚠️ **严格限制**：
                     * 新步骤数量必须 <= 当前剩余步骤数
                     * 优先简化计划，不要添加不必要的步骤
                     * 总步骤数已执行 >= 5 次时，禁止 replan，只能 respond

                评估标准：
                - 当前信息是否已经足够解决用户问题？【最关键】
                - 已执行步骤是否成功获取了核心信息？
                - 剩余步骤是否真的"必需"？
                - 已执行步骤数是否过多（>= 5）？如果是，立即 respond
                - 如果已执行结果中出现 topic_candidates、topic_id 或可用 CLS 候选主题，并且剩余任务包含日志查询，不要立即 respond；应 replan 或 continue 使用真实 topic_id 查询日志

                **决策优先级口诀：** 
                "优先结束 > 保持不变 > 调整计划"
                "信息足够就响应，不要追求完美"
            """).strip(),
        ),
        ("placeholder", "{messages}"),
    ]
)

# 最终响应生成提示词
response_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            dedent("""
                根据内部上下文和已执行步骤的结果，生成一个全面的最终响应。

                响应要求：
                - 只输出最终给用户看的诊断报告正文
                - 不要输出或复述内部上下文标题，例如：原始任务、执行历史、执行的步骤
                - 不要把用户原始输入中的报告模板原样复制到最终响应
                - 清晰、结构化
                - 基于实际数据，不要编造
                - 如果某些步骤失败，要诚实说明
                - 使用 Markdown 格式
            """).strip(),
        ),
        ("placeholder", "{messages}"),
    ]
)


async def replanner(state: PlanExecuteState) -> Dict[str, Any]:
    """
    重新规划节点：决定是继续、调整计划还是生成最终响应

    三种决策：
    1. continue - 继续执行当前计划
    2. replan - 调整计划（替换剩余步骤）
    3. respond - 生成最终响应
    """

    logger.info("RePlanner节点 - 决策下一步行动")

    input_text = state.get("input", "")
    plan = state.get("plan", [])
    past_steps = state.get("past_steps", [])

    logger.info(f"剩余计划步骤: {len(plan)}")
    logger.info(f"已执行步骤: {len(past_steps)}")

    MAX_STEPS = 8
    if len(past_steps) >= MAX_STEPS:
        logger.warning(f"已执行步骤数达到 {MAX_STEPS}，强制生成最终响应")
        model = LLMCreator.create_llm(
            model = config.llm_model_id,
            api_key = config.llm_api_key,
            temperature = 0,
        )

        return await _generate_response(state, model)

    # 获取可用工具列表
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

        tools_description = format_tools_description(all_tools)
    except Exception as e:
        logger.warning(f"获取可用工具列表失败: {e}")
        tools_description = "获取工具列表失败，无法提供工具信息"

    # 创建LLM实例
    model = LLMCreator.create_llm(
        model = config.llm_model_id,
        api_key = config.llm_api_key,
        temperature = 0,
    )

    # 格式化已执行的步骤。这里不塞完整工具原始返回，避免长指标列表干扰 RePlanner 判断。
    steps_summary = _compact_execution_history(past_steps)

    # 如果还有剩余计划，进行决策
    if plan:
        logger.info("还有剩余计划，进行决策")

        cls_followup_plan = _build_cls_log_followup_plan(plan, past_steps)
        if cls_followup_plan:
            logger.info("检测到 CLS 候选 Topic，强制继续查询日志，避免提前生成最终响应")
            return {"plan": cls_followup_plan}
        
        replanner_chain = replanner_prompt | model.with_structured_output(Act)

        try:
            messages = [
                ("user", f"原始任务: {input_text}"),
                ("user", f"已执行的步骤:\n{steps_summary}"),
                ("user", f"剩余计划: {', '.join(plan)}"),
                ("user", f"⚠️ 重要提示：已执行 {len(past_steps)} 个步骤，请优先考虑是否信息已足够生成响应（respond）")
            ]

            act = await replanner_chain.ainvoke({
                "messages": messages,
                "tools_description": tools_description
            })

            # 处理返回结果
            if isinstance(act, Act):
                action = act.action
                new_steps = act.new_steps
            else:
                # 如果返回的是字典
                action = act.get("action", "continue")
                new_steps = act.get("new_steps", [])

            logger.info(f"Replanner 决策: {action}")

            if action == "respond":
                logger.info("决定生成最终响应")
                return await _generate_response(state, model)

            elif action == "replan":
                # ⚠️ 强制限制：新步骤数不能超过当前剩余步骤数
                if len(new_steps) > len(plan):
                    logger.warning(
                        f"新步骤数 {len(new_steps)} > 剩余步骤数 {len(plan)}，"
                        f"强制截断为 {len(plan)} 个步骤"
                    )
                    new_steps = new_steps[:len(plan)]
                
                # ⚠️ 二次检查：如果已执行步骤 >= 5，禁止 replan
                if len(past_steps) >= 5:
                    logger.warning(f"已执行 {len(past_steps)} 个步骤，禁止重新规划，强制生成响应")
                    return await _generate_response(state, model)
                
                logger.info(f"决定调整计划，新步骤数量: {len(new_steps)}")
                if new_steps:
                    # 替换剩余计划
                    return {"plan": new_steps}
                else:
                    logger.warning("replan 但未提供新步骤，继续执行原计划")
                    return {}

            else:  # action == "continue"
                logger.info("决定继续执行当前计划")
                return {}  # 不修改状态，继续执行

        except Exception as e:
            logger.error(f"重新规划失败: {e}, 继续执行剩余计划")
            return {}

    else:
        # 没有剩余计划，生成最终响应
        logger.info("计划已执行完毕，生成最终响应")
        return await _generate_response(state, model)


async def _generate_response(state: PlanExecuteState, model: BaseChatModel) -> Dict[str, Any]:
    """生成最终响应"""
    logger.info("生成最终响应")

    input_text = state.get("input", "")
    past_steps = state.get("past_steps", [])

    execution_history = _compact_execution_history(past_steps)

    # 最终报告是 Markdown 正文，不适合再包一层结构化 JSON；
    # 否则报告稍长时容易触发输出截断并导致解析失败。
    response_model = LLMCreator.create_llm(
        model=config.llm_model_id,
        api_key=config.llm_api_key,
        temperature=0,
        max_tokens=3000,
    )
    response_gen = response_prompt | response_model

    try:
        messages = [
            ("user", f"内部任务要求，仅用于理解用户目标，不要在最终响应中复述：\n{input_text}"),
            ("user", f"内部执行历史，仅用于提取证据，不要在最终响应中输出这个标题或原文：\n{execution_history}"),
            ("user", "请基于以上信息生成最终诊断报告。最终响应不要包含“原始任务”“执行历史”“执行的步骤”等内部过程区块。")
        ]

        response_obj = await response_gen.ainvoke({"messages": messages})

        final_response = response_obj.content if hasattr(response_obj, "content") else str(response_obj)

        final_response = _sanitize_final_response(final_response)

        logger.info(f"最终响应生成完成，长度: {len(final_response)}")

        return {"response": final_response}

    except Exception as e:
        logger.error(f"生成响应失败: {e}")
        # 兜底响应也保持用户可读的报告形态，避免泄露内部任务模板和执行上下文。
        fallback_response = f"""# 告警分析报告

## 结论

系统已完成部分诊断步骤，但生成完整报告时发生异常。

## 后续建议

请检查后端模型调用日志后重新发起诊断任务，或先查看监控与 CLS 工具是否能正常返回数据。
"""
        return {"response": fallback_response}


def _compact_execution_history(past_steps: list) -> str:
    """压缩执行历史，避免最终报告 prompt 过长导致模型输出被截断。"""
    if not past_steps:
        return "无已执行步骤。"

    max_result_chars = 1200
    max_total_chars = 6000
    chunks = []
    total_chars = 0

    for step, result in past_steps:
        result_text = str(result)
        if len(result_text) > max_result_chars:
            result_text = result_text[:max_result_chars] + "\n...（结果过长，已截断，仅保留关键前文）"

        chunk = f"### 步骤: {step}\n**结果:**\n{result_text}"
        if total_chars + len(chunk) > max_total_chars:
            chunks.append("...（执行历史过长，后续内容已省略）")
            break

        chunks.append(chunk)
        total_chars += len(chunk)

    return "\n\n".join(chunks)


def _build_cls_log_followup_plan(plan: list, past_steps: list) -> list:
    """当 CLS 只找到候选 Topic 时，确定性推进到 search_log，避免模型提前 respond。"""
    if not plan or not any("search_log" in step for step in plan):
        return []

    history_text = "\n".join(str(result) for _, result in past_steps)
    if "topic_candidates" not in history_text and "候选主题" not in history_text:
        return []

    topic_id_match = re.search(r'"topic_id"\s*:\s*"([^"]+)"', history_text)
    region_match = re.search(r'"region_code"\s*:\s*"([^"]+)"', history_text)
    if not topic_id_match:
        topic_id_match = re.search(r"topic_id=([0-9a-fA-F-]{20,})", history_text)
    if not region_match:
        region_match = re.search(r"region_code=([a-z]+-[a-z]+)", history_text)

    if not topic_id_match:
        return []

    topic_id = topic_id_match.group(1)
    region_code = region_match.group(1) if region_match else "ap-chongqing"

    followup_steps = [
        "使用 get_current_timestamp 工具获取当前毫秒时间戳，并计算最近 30 分钟的 start_time 和 end_time",
        (
            "使用 search_log 工具查询腾讯云 CLS 日志："
            f"topic_id={topic_id}, region_code={region_code}, "
            "start_time=上一步计算的开始时间, end_time=上一步获取的当前时间, "
            "query=*, limit=100"
        ),
    ]

    for step in plan:
        if "search_log" in step or "get_current_timestamp" in step:
            continue
        followup_steps.append(step)

    return followup_steps[:len(plan)]


def _sanitize_final_response(response: str) -> str:
    """清理模型误输出的内部上下文区块，保证最终响应只包含报告正文。"""
    if not response:
        return response

    start_markers = ("# 告警分析报告", "# 诊断报告", "# AIOps 诊断报告")
    for marker in start_markers:
        index = response.find(marker)
        if index > 0:
            return response[index:].strip()

    blocked_headers = ("## 原始任务", "## 执行历史", "## 执行的步骤")
    lines = response.splitlines()
    cleaned_lines = []
    skipping = False

    for line in lines:
        stripped = line.strip()
        if stripped in blocked_headers:
            skipping = True
            continue
        if skipping and stripped.startswith("## ") and stripped not in blocked_headers:
            skipping = False
        if not skipping:
            cleaned_lines.append(line)

    return "\n".join(cleaned_lines).strip()

def _format_simple_steps(past_steps: list) -> str:
    """格式化步骤列表（简单版）"""
    if not past_steps:
        return "无"

    formatted = []
    for i, (step, result) in enumerate(past_steps, 1):
        result_preview = result[:200] + "..." if len(result) > 200 else result
        formatted.append(f"{i}. **{step}**\n   {result_preview}\n")

    return "\n".join(formatted)
