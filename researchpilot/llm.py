"""LLM factory. API keys come from .env instead of Colab userdata."""
import os
from functools import lru_cache

from .config import LLM_PROVIDER, MODEL_CONFIG


@lru_cache(maxsize=None)
def _build_llm(provider: str):
    from langchain.chat_models import init_chat_model

    if provider not in MODEL_CONFIG:
        raise ValueError(f"Unsupported provider: {provider}. Choose from {list(MODEL_CONFIG)}")

    cfg = MODEL_CONFIG[provider]
    api_key = os.getenv(cfg["api_key_env"])
    if not api_key:
        raise RuntimeError(
            f"Missing {cfg['api_key_env']}. Copy .env.example to .env and set it "
            f"(or change LLM_PROVIDER)."
        )
    return init_chat_model(
        cfg["model"], model_provider=provider, api_key=api_key, temperature=0
    )


def get_llm(provider: str | None = None):
    return _build_llm(provider or LLM_PROVIDER)
