"""llm.py against a pretend Gemini. No real call is made."""
import asyncio
import json

import httpx2
import pytest

from app import llm

TEXT = [{"text": "Hel"}, {"text": "lo"}, {"text": "", "thoughtSignature": "sig"}]


def sse(parts):
    chunks = [{"candidates": [{"content": {"role": "model", "parts": [part]}}]} for part in parts]
    return httpx2.Response(200, text="".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks))


@pytest.fixture
def gemini(monkeypatch):
    """Give the pretend answers in order. Returns the list of (model, body) that were asked."""
    def setup(*answers):
        asked, answers = [], list(answers)

        def reply(request):
            asked.append((request.url.path.split("/")[-1].split(":")[0], json.loads(request.content)))
            return answers.pop(0)
        monkeypatch.setenv("GEMINI_API_KEY", "fake")
        monkeypatch.setattr(llm, "TRANSPORT", httpx2.MockTransport(reply))
        monkeypatch.setattr(llm, "RETRY_WAIT_SECONDS", 0)
        return asked
    return setup


def ask(**options):
    async def go():
        return [event async for event in llm.stream("system", [], [], **options)]
    return asyncio.run(go())


def test_streams_text_and_returns_all_parts(gemini):
    asked = gemini(sse(TEXT))
    events = ask()
    assert events[:2] == [("text", "Hel"), ("text", "lo")]
    kind, parts = events[-1]
    assert kind == "parts" and "".join(p["text"] for p in parts) == "Hello"
    assert parts[-1]["thoughtSignature"] == "sig"  # Gemini needs its signature back
    assert asked[0][0] == "gemini-3.5-flash-lite"


def test_function_call_is_kept_exactly(gemini):
    call = {"functionCall": {"name": "view_cart", "args": {}, "id": "1"}, "thoughtSignature": "sig"}
    gemini(sse([call]))
    assert ask() == [("parts", [call])]


@pytest.mark.parametrize("status", [429, 500, 503])
def test_busy_waits_once_then_uses_the_backup(gemini, status):
    asked = gemini(httpx2.Response(status), httpx2.Response(status), sse(TEXT))
    assert ask()[0] == ("text", "Hel")
    assert [model for model, _ in asked] == ["gemini-3.5-flash-lite"] * 2 + ["gemini-3.1-flash-lite"]


def test_all_busy_gives_one_clear_error(gemini):
    gemini(*[httpx2.Response(429)] * 3)
    with pytest.raises(llm.LLMError):
        ask()


def test_a_tool_call_written_as_text_is_never_shown(gemini):
    gemini(sse([{"text": "<function_call>place_order</function_call>"}]), sse(TEXT))
    assert ask()[0] == ("text", "Hel")


def test_empty_answer_is_tried_again(gemini):
    gemini(sse([{"text": ""}]), sse(TEXT))
    assert ask()[0] == ("text", "Hel")


def test_errors_never_contain_the_key(gemini):
    gemini(httpx2.Response(400, text="bad key fake"))
    with pytest.raises(llm.LLMError) as error:
        ask()
    assert "fake" not in str(error.value)


def test_tools_can_be_switched_off(gemini):
    asked = gemini(sse(TEXT))
    ask(allow_tools=False)
    assert asked[0][1]["toolConfig"]["functionCallingConfig"]["mode"] == "NONE"


def test_every_retry_is_logged_without_the_key(gemini, caplog):
    gemini(httpx2.Response(429), sse(TEXT))
    ask()
    assert "gemini-3.5-flash-lite: busy (429)" in caplog.text and "fake" not in caplog.text


def test_reports_tokens_including_thinking(gemini):
    usage = {"promptTokenCount": 100, "candidatesTokenCount": 5, "thoughtsTokenCount": 3}
    chunk = {"candidates": [{"content": {"parts": [{"text": "Hi"}]}}], "usageMetadata": usage}
    gemini(httpx2.Response(200, text=f"data: {json.dumps(chunk)}\n\n"))
    assert ("usage", {"model": "gemini-3.5-flash-lite", "input_tokens": 100, "output_tokens": 8}) in ask()
