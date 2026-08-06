import httpx
import pytest

from app.embed.gemini import GeminiEmbeddingClient


def _client(handler):
    return GeminiEmbeddingClient(
        model="gemini-embedding-001", api_key="k",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_sends_key_header_and_parses_plural_shape():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"embeddings": [{"values": [0.1, 0.2]}]})

    assert _client(handler).embed("hello") == [0.1, 0.2]
    assert seen["url"].endswith("/v1beta/models/gemini-embedding-001:embedContent")
    assert seen["key"] == "k"
    assert "hello" in seen["body"]
    assert "output_dimensionality" in seen["body"]


def test_parses_singular_shape():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embedding": {"values": [0.3]}})

    assert _client(handler).embed("x") == [0.3]


def test_unexpected_shape_raises_clear_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"nope": 1})

    with pytest.raises(ValueError, match="Unexpected"):
        _client(handler).embed("x")


def test_missing_api_key_raises_before_any_request():
    with pytest.raises(ValueError, match="API key"):
        GeminiEmbeddingClient(model="m", api_key="").embed("x")


def test_http_error_includes_response_body_and_redacts_key():
    # Uses a realistic multi-character key rather than the shared _client()
    # fixture's "k": a single-letter key would also match the "k" inside the
    # word "key" in the message text, corrupting the very text we assert on.
    secret = "secret-api-key-value"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, text=f'{{"error":{{"message":"API key not valid: {secret}"}}}}'
        )

    client = GeminiEmbeddingClient(
        model="gemini-embedding-001", api_key=secret,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(httpx.HTTPStatusError) as err:
        client.embed("x")
    assert "API key not valid" in str(err.value)   # real reason surfaced
    assert secret not in str(err.value)             # the key itself is redacted
