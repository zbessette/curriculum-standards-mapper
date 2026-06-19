from __future__ import annotations

from typing import Callable


class FakeChatClient:
    """Deterministic chat client for tests. Pass a fixed string or a callable."""

    def __init__(self, response: str | Callable[[str], str]) -> None:
        self._response = response

    def complete(self, prompt: str) -> str:
        if callable(self._response):
            return self._response(prompt)
        return self._response
