"""
创建大语言模型
"""

from app.config import config
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

class LLMCreator:
    """大语言模型创建器"""

    @staticmethod
    def create_llm(
        model_provider: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        streaming: bool = False,
        enable_thinking: bool = False
    )-> BaseChatModel:
        
        """创建大语言模型"""

        extra_body = {}
        extra_body["streaming"] = streaming
        extra_body["enable_thinking"] = enable_thinking
        llm = init_chat_model(
            model_provider=model_provider or "openai",
            model=model or config.llm_model_id,
            api_key=api_key or config.llm_api_key,
            base_url=base_url or config.llm_base_url,
            temperature=temperature,
            streaming=streaming,
            max_tokens=max_tokens,
            extra_body=extra_body if extra_body else None
        )
        return llm


# 全局单例
llm_creator = LLMCreator()