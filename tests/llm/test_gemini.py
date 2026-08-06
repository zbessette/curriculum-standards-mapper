import httpx
import pytest

from app.llm.gemini import GeminiChatClient


def _client(handler):
    return GeminiChatClient(
        model="gemini-3.5-flash-lite", api_key="k",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_posts_to_interactions_and_returns_output_text():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.read().decode()
        seen["key"] = request.headers.get("x-goog-api-key")
        return httpx.Response(200, json={"output_text": '{"verdict":"yes"}'})

    assert _client(handler).complete("prompt here") == '{"verdict":"yes"}'
    assert seen["url"].endswith("/v1beta/interactions")
    assert seen["key"] == "k"
    assert "prompt here" in seen["body"]
    assert "application/json" in seen["body"]


def test_missing_output_text_raises_clear_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"steps": []})

    with pytest.raises(ValueError, match="output_text"):
        _client(handler).complete("x")


def test_missing_api_key_raises():
    with pytest.raises(ValueError, match="API key"):
        GeminiChatClient(model="m", api_key="").complete("x")


def test_http_error_includes_response_body():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text='{"error":{"message":"quota exceeded"}}')

    with pytest.raises(httpx.HTTPStatusError) as err:
        _client(handler).complete("x")
    assert "quota exceeded" in str(err.value)
