from __future__ import annotations

import httpx

_DEFAULT_HOST = "https://generativelanguage.googleapis.com"


class GeminiEmbeddingClient:
    """Embeddings via the Gemini Developer API (satisfies EmbeddingClient)."""

    def __init__(self, model: str, api_key: str, host: str = _DEFAULT_HOST,
                 output_dimensionality: int = 768,
                 client: httpx.Client | None = None) -> None:
        self.model = model
        self.api_key = api_key
        self.host = host.rstrip("/")
        self.output_dimensionality = output_dimensionality
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=60.0)

    def embed(self, text: str) -> list[float]:
        if not self.api_key:
            raise ValueError("Gemini API key is not set (Settings -> API key).")
        resp = self._client.post(
            f"{self.host}/v1beta/models/{self.model}:embedContent",
            headers={"x-goog-api-key": self.api_key},
            json={
                "content": {"parts": [{"text": text}]},
                "output_dimensionality": self.output_dimensionality,
            },
        )
        resp.raise_for_status()
        return _extract_values(resp.json())

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "GeminiEmbeddingClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _extract_values(payload: dict) -> list[float]:
    """Response shape varies by model: {"embeddings":[{...}]} or {"embedding":{...}}."""
    if isinstance(payload.get("embeddings"), list) and payload["embeddings"]:
        return list(payload["embeddings"][0]["values"])
    if isinstance(payload.get("embedding"), dict):
        return list(payload["embedding"]["values"])
    raise ValueError(f"Unexpected Gemini embedding response keys: {sorted(payload)}")
