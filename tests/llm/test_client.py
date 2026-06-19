import httpx
from app.llm.client import OllamaChatClient
from app.llm.fake import FakeChatClient


def test_fake_returns_configured_response():
    c = FakeChatClient('{"verdict": "yes", "rationale": "ok"}')
    assert c.complete("anything") == '{"verdict": "yes", "rationale": "ok"}'


def test_fake_accepts_callable():
    c = FakeChatClient(lambda prompt: "PARTIAL" if "net" in prompt else "NO")
    assert c.complete("a net thing") == "PARTIAL"
    assert c.complete("other") == "NO"


def test_ollama_chat_client_parses_message_content():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = request.read().decode()
        assert "format" in body
        return httpx.Response(200, json={"message": {"role": "assistant",
                                                     "content": '{"verdict":"yes"}'}})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    c = OllamaChatClient(model="qwen2.5:3b", client=http)
    assert c.complete("hi") == '{"verdict":"yes"}'
