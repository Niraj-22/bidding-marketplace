"""Provider interfaces for every AI feature.

Features depend only on `LLMProvider` / `EmbeddingProvider`. Which implementation runs is chosen
by environment variables (LLM_PROVIDER, EMBED_PROVIDER), so swapping Groq for a local Ollama, a
rented GPU running vLLM, or nothing at all is a config change, not a code change.
"""

import json
import logging
import re
import time
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import get_settings

log = logging.getLogger("ai")


class AIUnavailable(Exception):
    """The model is down, slow, unconfigured, or returned output we refuse to trust.
    Callers catch this and fall back to a non-AI path; the app keeps working."""


class LLMProvider(Protocol):
    name: str
    model: str

    async def complete(self, messages: list[dict], *, schema: dict | None = None,
                       temperature: float = 0.1, max_tokens: int = 700) -> str: ...


class EmbeddingProvider(Protocol):
    name: str
    model: str
    dim: int

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


# --------------------------------------------------------------------------- call statistics
STATS: dict[str, dict] = {}


def record(feature: str, ok: bool, seconds: float, note: str = "") -> None:
    s = STATS.setdefault(feature, {"calls": 0, "failures": 0, "last_seconds": None, "last_error": None})
    s["calls"] += 1
    s["last_seconds"] = round(seconds, 3)
    if not ok:
        s["failures"] += 1
        s["last_error"] = note[:200]


# --------------------------------------------------------------------------- factories
_llm: LLMProvider | None = None
_embedder: EmbeddingProvider | None = None


def reset_providers() -> None:
    global _llm, _embedder
    _llm = _embedder = None


def get_llm() -> LLMProvider:
    global _llm
    if _llm is None:
        from app.ai.openai_compat import build_llm

        _llm = build_llm(get_settings())
    return _llm


def get_embedder() -> EmbeddingProvider:
    global _embedder
    if _embedder is None:
        from app.ai.embeddings import build_embedder

        _embedder = build_embedder(get_settings())
    return _embedder


# --------------------------------------------------------------------------- structured output
T = TypeVar("T", bound=BaseModel)


def _extract_json(text: str) -> object:
    text = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start:end + 1])
        raise


async def complete_json(feature: str, messages: list[dict], model: type[T],
                        max_tokens: int = 700) -> T:
    """Ask the model for JSON that must validate against `model`.
    The schema is sent as a constraint when the server supports it (Ollama/vLLM compile it to a
    grammar), validated with Pydantic regardless, and one repair round is attempted on failure.
    Anything still invalid raises AIUnavailable: invalid output never reaches the UI."""
    llm = get_llm()
    schema = model.model_json_schema()
    convo = list(messages)
    last_error = ""
    for attempt in range(2):
        started = time.perf_counter()
        raw = ""
        try:
            raw = await llm.complete(convo, schema=schema, max_tokens=max_tokens)
            data = _extract_json(raw)
            result = model.model_validate(data)
            record(feature, True, time.perf_counter() - started)
            return result
        except AIUnavailable as e:  # transport problem: do not retry a down server
            record(feature, False, time.perf_counter() - started, str(e))
            raise
        except (ValueError, ValidationError) as e:
            last_error = str(e)
            record(feature, False, time.perf_counter() - started, f"invalid output: {last_error}")
            log.warning("%s: invalid model output (attempt %d): %s", feature, attempt + 1, last_error[:200])
            convo = convo + [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": "That was not valid. Reply with ONLY a JSON object that "
                                            f"matches the schema. Problem: {last_error[:300]}"},
            ]
    raise AIUnavailable(f"model returned invalid JSON twice: {last_error[:200]}")
