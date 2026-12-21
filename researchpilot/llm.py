"""LLM factory. API keys come from .env instead of Colab userdata."""
import os
from functools import lru_cache

from .config import LLM_PROVIDER, MODEL_CONFIG


def _get_api_key(env_name: str) -> str | None:
    """Read API key from environment variables or Streamlit secrets."""
    val = os.getenv(env_name)
    if val:
        return val
    try:
        import streamlit as st
        secret_val = st.secrets.get(env_name)
        if secret_val:
            os.environ[env_name] = str(secret_val)
            return str(secret_val)
    except Exception:
        pass
    return None


@lru_cache(maxsize=None)
def _build_llm(provider: str):
    from langchain.chat_models import init_chat_model

    if provider not in MODEL_CONFIG:
        raise ValueError(f"Unsupported provider: {provider}. Choose from {list(MODEL_CONFIG)}")

    cfg = MODEL_CONFIG[provider]
    api_key = _get_api_key(cfg["api_key_env"])
    if not api_key:
        raise RuntimeError(
            f"Missing {cfg['api_key_env']}. Set it in .env or Streamlit secrets "
            f"(or change LLM_PROVIDER)."
        )
    return init_chat_model(
        cfg["model"], model_provider=provider, api_key=api_key, temperature=0
    )


def get_llm(provider: str | None = None):
    return _build_llm(provider or LLM_PROVIDER)


PROVIDER_LABELS = {
    "groq": "Groq",
    "google_genai": "Google Gemini",
    "openai": "OpenAI",
}


def get_available_providers() -> list[dict]:
    """Return provider metadata without exposing API keys."""
    return [
        {
            "id": provider_id,
            "label": PROVIDER_LABELS.get(provider_id, provider_id),
            "model": cfg["model"],
            "configured": bool(_get_api_key(cfg["api_key_env"])),
            "default": provider_id == LLM_PROVIDER,
        }
        for provider_id, cfg in MODEL_CONFIG.items()
    ]
