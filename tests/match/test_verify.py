from app.llm.fake import FakeChatClient
from app.match.verify import verify_pair


def test_parses_verdict_and_rationale():
    chat = FakeChatClient('{"verdict": "Partial", "rationale": "Mentions it briefly."}')
    verdict, rationale = verify_pair(chat, "passage", "standard")
    assert verdict == "partial"
    assert rationale == "Mentions it briefly."


def test_includes_passage_and_standard_in_prompt():
    seen = {}

    def capture(prompt: str) -> str:
        seen["prompt"] = prompt
        return '{"verdict": "yes", "rationale": "x"}'

    verify_pair(FakeChatClient(capture), "PASSAGE_TEXT", "STANDARD_TEXT")
    assert "PASSAGE_TEXT" in seen["prompt"]
    assert "STANDARD_TEXT" in seen["prompt"]


def test_unparseable_response_yields_empty_verdict():
    verdict, rationale = verify_pair(FakeChatClient("not json at all"), "p", "s")
    assert verdict == "" and rationale == ""


def test_handles_braces_in_text():
    seen = {}

    def capture(prompt: str) -> str:
        seen["prompt"] = prompt
        return '{"verdict": "yes", "rationale": "ok"}'

    verdict, _ = verify_pair(FakeChatClient(capture), "configure {LAN} {x}", "apply {NGSS}")
    assert verdict == "yes"
    assert "{LAN}" in seen["prompt"] and "{NGSS}" in seen["prompt"]  # braces verbatim
