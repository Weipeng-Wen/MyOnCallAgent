"""
测试代码
"""


from app.core.llm_creator import LLMCreator

llm = LLMCreator.create_llm()

print(llm.invoke("hello"))