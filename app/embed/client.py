from __future__ import annotations

from typing import Protocol

import httpx


class EmbeddingClient(Protocol):
    def embed(self, text: str) -> list[float]: ...


class OllamaEmbeddingClient:
    def __init__(
        self,
        model: str,
        host: str = "http://localhost:11434",
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=60.0)

    def embed(self, text: str) -> list[float]:
        resp = self._client.post(
            f"{self.host}/api/embeddings",
            json={"model": self.model, "prompt": text},
        )
        resp.raise_for_status()
        return resp.json()["embedding"]

    def close(self) -> None:
        """Close the underlying HTTP client only if we created it."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "OllamaEmbeddingClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
