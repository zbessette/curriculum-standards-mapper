from __future__ import annotations

from typing import Protocol

import httpx


class ChatClient(Protocol):
    def complete(self, prompt: str) -> str: ...


class OllamaChatClient:
    def __init__(self, model: str, host: str = "http://localhost:11434",
                 client: httpx.Client | None = None) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=120.0)

    def complete(self, prompt: str) -> str:
        resp = self._client.post(
            f"{self.host}/api/chat",
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": "json",
                "options": {"temperature": 0},
            },
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "OllamaChatClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
