"""One HTTP client for every OpenAI-compatible chat endpoint.

Groq, Ollama (local or on a rented GPU), vLLM and LM Studio all speak this protocol, so the
"providers" below are only presets of base URL, default model and JSON mode.
"""

import json
from collections.abc import AsyncIterator

import httpx

from app.ai.base import AIUnavailable
from app.config import Settings

PRESETS = {
    # json_mode: "schema" = send the JSON schema (server enforces it); "object" = plain JSON mode
    "groq": dict(base_url="https://api.groq.com/openai/v1", model="openai/gpt-oss-120b",
                 json_mode="object"),
    "ollama": dict(base_url="", model="qwen2.5:3b-instruct", json_mode="schema"),
    "openai_compat": dict(base_url="", model="", json_mode="schema"),
}


class OpenAICompatLLM:
    def __init__(self, name: str, base_url: str, model: str, api_key: str, json_mode: str,
                 timeout: float) -> None:
        self.name, self.model, self.json_mode = name, model, json_mode
        self._base = base_url.rstrip("/")
        self._key = api_key
        self._timeout = timeout

    async def complete(self, messages: list[dict], *, schema: dict | None = None,
                       temperature: float = 0.1, max_tokens: int = 700) -> str:
        body: dict = {"model": self.model, "messages": messages, "temperature": temperature,
                      "max_tokens": max_tokens}
        if "gpt-oss" in self.model:
            # Reasoning model: hidden reasoning tokens count against max_tokens, so keep the effort
            # low and leave head-room, otherwise the visible JSON answer gets cut off.
            body["reasoning_effort"] = "low"
            body["max_tokens"] = max_tokens + 1500
        if schema is not None:
            if self.json_mode == "schema":
                body["response_format"] = {"type": "json_schema", "json_schema": {
                    "name": "result", "schema": schema, "strict": True}}
            else:
                body["response_format"] = {"type": "json_object"}
                # json_object mode needs the shape spelled out in the prompt
                body["messages"] = [*messages[:-1], {**messages[-1], "content": messages[-1]["content"]
                                    + "\n\nReturn a single JSON object matching this JSON Schema:\n"
                                    + _compact(schema)}]
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                r = await client.post(f"{self._base}/chat/completions", json=body, headers=headers)
        except httpx.HTTPError as e:
            raise AIUnavailable(f"{self.name} unreachable: {type(e).__name__}") from e
        if r.status_code >= 400:
            raise AIUnavailable(f"{self.name} returned HTTP {r.status_code}: {r.text[:160]}")
        try:
            return r.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as e:
            raise AIUnavailable(f"{self.name} sent an unexpected response") from e


    async def stream(self, messages: list[dict], *, temperature: float = 0.2,
                     max_tokens: int = 500) -> AsyncIterator[str]:
        """Yield the answer as it is generated (server-sent events from the provider)."""
        body: dict = {"model": self.model, "messages": messages, "temperature": temperature,
                      "max_tokens": max_tokens, "stream": True}
        if "gpt-oss" in self.model:
            body["reasoning_effort"] = "low"
            body["max_tokens"] = max_tokens + 1500
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(self._timeout, read=self._timeout * 3)) as client:
                async with client.stream("POST", f"{self._base}/chat/completions", json=body,
                                         headers=headers) as r:
                    if r.status_code >= 400:
                        raise AIUnavailable(f"{self.name} returned HTTP {r.status_code}: "
                                            f"{(await r.aread()).decode(errors='ignore')[:160]}")
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            delta = json.loads(data)["choices"][0]["delta"].get("content")
                        except (ValueError, KeyError, IndexError):
                            continue
                        if delta:
                            yield delta
        except httpx.HTTPError as e:
            raise AIUnavailable(f"{self.name} stream failed: {type(e).__name__}") from e

    async def list_models(self) -> list[str]:
        """Model ids the server offers (diagnostics only; empty on any error)."""
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{self._base}/models", headers=headers)
            r.raise_for_status()
            return sorted(m["id"] for m in r.json().get("data", []))
        except (httpx.HTTPError, KeyError, ValueError):
            return []


def _compact(schema: dict) -> str:
    import json

    return json.dumps(schema, separators=(",", ":"))


class DisabledLLM:
    name, model = "none", "none"

    async def complete(self, *a, **k) -> str:
        raise AIUnavailable("LLM disabled (LLM_PROVIDER=none)")

    async def stream(self, *a, **k):
        raise AIUnavailable("LLM disabled (LLM_PROVIDER=none)")
        yield ""  # pragma: no cover  (makes this an async generator)


def build_llm(s: Settings):
    provider = s.llm_provider.lower()
    if provider == "none":
        return DisabledLLM()
    if provider not in PRESETS:
        raise ValueError(f"unknown LLM_PROVIDER '{provider}' (use groq, ollama, openai_compat, none)")
    p = PRESETS[provider]
    base = s.llm_base_url or (s.ollama_base_url if provider == "ollama" else p["base_url"])
    key = s.groq_api_key if provider == "groq" else s.llm_api_key
    if provider == "groq" and not key:
        return _Unconfigured("groq: set GROQ_API_KEY to enable AI features")
    if not base:
        return _Unconfigured(f"{provider}: set LLM_BASE_URL")
    model = s.llm_model or p["model"]
    if not model:
        return _Unconfigured(f"{provider}: set LLM_MODEL")
    return OpenAICompatLLM(provider, base, model, key, p["json_mode"], s.llm_timeout_seconds)


class _Unconfigured:
    def __init__(self, why: str) -> None:
        self.name, self.model, self._why = "unconfigured", "none", why

    async def complete(self, *a, **k) -> str:
        raise AIUnavailable(self._why)

    async def stream(self, *a, **k):
        raise AIUnavailable(self._why)
        yield ""  # pragma: no cover
