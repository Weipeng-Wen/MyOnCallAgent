"""AIOps Agent - 通用工具函数"""

from typing import List

def format_tools_description(tools: List) -> str:
    """
    格式化工具描述信息
    """
    
    tool_descriptions = []
    for tool in tools:
        if hasattr(tool, 'name') and hasattr(tool, 'description'):
            tool_descriptions.append(f"- {tool.name}: {tool.description}")
    return "\n".join(tool_descriptions)