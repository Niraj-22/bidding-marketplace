"""Embedding providers. Groq has no embeddings endpoint, so the default is fastembed: a small
ONNX model (BAAI/bge-small-en-v1.5, 384 dimensions) that runs inside the API process, needs no
key and works with no internet (the model is baked into the Docker image)."""

import asyncio

import httpx

from app.ai.base import AIUnavailable
from app.config import Settings

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class FastEmbedProvider:
    name = "fastembed"

    def __init__(self, model: str, dim: int) -> None:
        self.model, self.dim = model, dim
        self._engine = None
        self._lock = asyncio.Lock()

    async def _load(self):
        async with self._lock:
            if self._engine is None:
                def build():
                    from fastembed import TextEmbedding

                    return TextEmbedding(self.model)

                try:
                    self._engine = await asyncio.to_thread(build)
                except Exception as e:  # noqa: BLE001
                    raise AIUnavailable(f"embedding model unavailable: {e}") from e
        return self._engine

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        engine = await self._load()
        return await asyncio.to_thread(lambda: [v.tolist() for v in engine.embed(texts)])

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_documents([QUERY_PREFIX + text]))[0]


class OllamaEmbedProvider:
    """Embeddings from an Ollama server (OpenAI-compatible /embeddings). The model must output
    384 dimensions to fit the schema's vector(384): `all-minilm` does."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, dim: int, timeout: float) -> None:
        self._base, self.model, self.dim, self._timeout = base_url.rstrip("/"), model, dim, timeout

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        try:
            async with httpx.AsyncClient(timeout=self._timeout * 4) as client:
                r = await client.post(f"{self._base}/embeddings",
                                      json={"model": self.model, "input": texts})
            r.raise_for_status()
            vecs = [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise AIUnavailable(f"ollama embeddings failed: {type(e).__name__}") from e
        if vecs and len(vecs[0]) != self.dim:
            raise AIUnavailable(f"{self.model} gives {len(vecs[0])} dims, schema expects {self.dim}")
        return vecs

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_documents([text]))[0]


class DisabledEmbedder:
    name, model, dim = "none", "none", 384

    async def embed_documents(self, texts):
        raise AIUnavailable("embeddings disabled (EMBED_PROVIDER=none)")

    async def embed_query(self, text):
        raise AIUnavailable("embeddings disabled (EMBED_PROVIDER=none)")


def build_embedder(s: Settings):
    provider = s.embed_provider.lower()
    if provider == "none":
        return DisabledEmbedder()
    if provider == "fastembed":
        return FastEmbedProvider(s.embed_model or "BAAI/bge-small-en-v1.5", s.embed_dim)
    if provider == "ollama":
        return OllamaEmbedProvider(s.llm_base_url or s.ollama_base_url, s.embed_model or "all-minilm",
                                   s.embed_dim, s.llm_timeout_seconds)
    raise ValueError(f"unknown EMBED_PROVIDER '{provider}' (use fastembed, ollama, none)")
