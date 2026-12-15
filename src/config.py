import logging
import os
import time

from dotenv import load_dotenv
from langchain_core.language_models.chat_models import BaseChatModel

load_dotenv()

PROVIDERS = ("gemini", "azure")


def _require(*names: str) -> dict[str, str]:
    missing = [n for n in names if not os.getenv(n)]
    if missing:
        raise RuntimeError(
            f"Missing {', '.join(missing)} in .env (see .env.example)"
        )
    return {n: os.environ[n] for n in names}


def get_llm(temperature: float | None = None, role: str | None = None) -> BaseChatModel:
    """role lets one agent use another model, e.g. GEMINI_MODEL_WRITER."""
    suffix = f"_{role.upper()}" if role else ""
    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    if temperature is None:
        temperature = float(os.getenv("LLM_TEMPERATURE", "0.3"))

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        env = _require("GOOGLE_API_KEY", "GEMINI_MODEL")
        return ChatGoogleGenerativeAI(
            model=os.getenv(f"GEMINI_MODEL{suffix}") or env["GEMINI_MODEL"],
            google_api_key=env["GOOGLE_API_KEY"],
            temperature=temperature,
            max_retries=3,
        )

    if provider == "azure":
        from langchain_openai import AzureChatOpenAI

        env = _require(
            "AZURE_OPENAI_ENDPOINT",
            "AZURE_OPENAI_API_KEY",
            "AZURE_OPENAI_DEPLOYMENT",
            "AZURE_OPENAI_API_VERSION",
        )
        return AzureChatOpenAI(
            azure_endpoint=env["AZURE_OPENAI_ENDPOINT"],
            api_key=env["AZURE_OPENAI_API_KEY"],
            azure_deployment=os.getenv(f"AZURE_OPENAI_DEPLOYMENT{suffix}") or env["AZURE_OPENAI_DEPLOYMENT"],
            api_version=env["AZURE_OPENAI_API_VERSION"],
            temperature=temperature,
            max_retries=3,
        )

    raise ValueError(
        f"Unknown LLM_PROVIDER '{provider}'. Use one of: {', '.join(PROVIDERS)}"
    )


TRANSIENT_MARKERS = ("503", "502", "500", "504", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED",
                     "DEADLINE_EXCEEDED", "overloaded", "high demand", "timed out", "timeout", "Connection")


def _is_transient(err: Exception) -> bool:
    text = f"{type(err).__name__} {err}"
    return any(m.lower() in text.lower() for m in TRANSIENT_MARKERS)


logger = logging.getLogger("pipeline.llm")


def invoke_resilient(messages, *, role: str | None = None, schema=None,
                     temperature: float | None = None, config=None, attempts: int = 3,
                     fallback: bool = True):
    """Retry temporary errors with backoff, then fall back to the default model."""
    last: Exception | None = None
    for r in ([role, None] if (role and fallback) else [role]):
        if r is None and role:
            logger.warning("LLM role '%s' failed (%s); falling back to the default model", role, last)
        for attempt in range(attempts):
            try:
                llm = get_llm(temperature=temperature, role=r)
                if schema is not None:
                    llm = llm.with_structured_output(schema)
                return llm.invoke(messages, config=config)
            except Exception as err:
                if not _is_transient(err):
                    raise
                last = err
                if attempt < attempts - 1:
                    time.sleep(2 ** (attempt + 1))
    raise RuntimeError(f"LLM unavailable after {attempts} attempts per model: {last}") from last
