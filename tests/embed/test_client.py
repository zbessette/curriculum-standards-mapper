import httpx
from app.embed.fake import FakeEmbeddingClient
from app.embed.client import OllamaEmbeddingClient


def test_fake_is_deterministic_and_normalized():
    c = FakeEmbeddingClient(dim=8)
    a1 = c.embed("networking")
    a2 = c.embed("networking")
    b = c.embed("cybersecurity")
    assert a1 == a2                       # deterministic
    assert a1 != b                        # different inputs differ
    assert len(a1) == 8
    assert abs(sum(x * x for x in a1) - 1.0) < 1e-5   # unit length


def test_ollama_client_parses_embedding_response():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embeddings"
        return httpx.Response(200, json={"embedding": [0.1, 0.2, 0.3]})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    c = OllamaEmbeddingClient(model="mxbai-embed-large", client=http)
    assert c.embed("hello") == [0.1, 0.2, 0.3]
