from __future__ import annotations

import httpx

_DEFAULT_HOST = "https://generativelanguage.googleapis.com"


class GeminiChatClient:
    """Text generation via the Gemini Interactions API (satisfies ChatClient)."""

    def __init__(self, model: str, api_key: str, host: str = _DEFAULT_HOST,
                 client: httpx.Client | None = None) -> None:
        self.model = model
        self.api_key = api_key
        self.host = host.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=120.0)

    def complete(self, prompt: str) -> str:
        if not self.api_key:
            raise ValueError("Gemini API key is not set (Settings -> API key).")
        resp = self._client.post(
            f"{self.host}/v1beta/interactions",
            headers={"x-goog-api-key": self.api_key},
            json={
                "model": self.model,
                "input": prompt,
                "generation_config": {"temperature": 0},
                "response_format": {"type": "text", "mime_type": "application/json"},
            },
        )
        resp.raise_for_status()
        body = resp.json()
        if "output_text" not in body:
            raise ValueError(
                f"Gemini response has no 'output_text'; keys were {sorted(body)}"
            )
        return body["output_text"]

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "GeminiChatClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
