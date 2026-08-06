from __future__ import annotations

import httpx

_DEFAULT_HOST = "https://generativelanguage.googleapis.com"


def _raise_with_body(resp: httpx.Response, api_key: str) -> None:
    """raise_for_status(), but keep the API's error body — that is where the real
    reason lives. The key is redacted in case a provider echoes the request."""
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        detail = resp.text[:500]
        if api_key:
            detail = detail.replace(api_key, "***")
        raise httpx.HTTPStatusError(
            f"{exc} Response body: {detail}", request=exc.request, response=exc.response
        ) from exc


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
        _raise_with_body(resp, self.api_key)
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
