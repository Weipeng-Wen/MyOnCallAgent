"""
通用Plan-Execute-Replan状态定义，基于LangGraph实现
"""

from typing import List, TypedDict, Annotated
import operator

class PlanExecuteState(TypedDict):
    """
    Plan-Execute-Replan状态定义
    """
    
    # 用户输入
    input: str

    # 计划列表
    plan: List[str]

    # 已执行的步骤历史(用operator.add进行累加)
    past_steps: Annotated[List[tuple], operator.add]

    # 最终响应/报告
    response: str