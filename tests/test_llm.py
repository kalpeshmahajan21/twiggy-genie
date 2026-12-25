"""llm.py against pretend providers. No real call is made."""
import asyncio
import json
import re
import time
from datetime import datetime, timezone

import httpx2
import pytest

from app import gemini, llm, sarvam

TEXT = [{"text": "Hel"}, {"text": "lo"}, {"text": "", "thoughtSignature": "sig"}]
GEMINI_1, GEMINI_2, SARVAM = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "sarvam-105b"


def sse(parts):
    """Gemini's streaming format."""
    chunks = [{"candidates": [{"content": {"role": "model", "parts": [part]}}]} for part in parts]
    return httpx2.Response(200, text="".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks))


def sarvam_sse(*deltas, usage=None):
    """Sarvam's streaming format, as we saw it in a real answer."""
    chunks = [{"choices": [{"index": 0, "delta": delta}]} for delta in deltas]
    if usage:
        chunks.append({"choices": [], "usage": usage})
    return httpx2.Response(200, text="".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n")


def limit(quota_id, wait="34s"):
    """Gemini's answer when a limit is reached."""
    details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]},
               {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": wait}]
    return httpx2.Response(429, json={"error": {"code": 429, "details": details}})


PER_DAY = "GenerateRequestsPerDayPerProjectPerModel-FreeTier"
PER_MINUTE = "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"


@pytest.fixture
def provider(monkeypatch):
    """Give the pretend answers in order. Returns the list of (model, body) that were asked."""
    def setup(*answers, models=(GEMINI_1, GEMINI_2, SARVAM), keys=("GEMINI_API_KEY", "SARVAM_API_KEY")):
        asked, answers = [], list(answers)

        def reply(request):
            body = json.loads(request.content)
            asked.append((body.get("model") or request.url.path.split("/")[-1].split(":")[0], body))
            answer = answers.pop(0)
            return answer() if callable(answer) else answer
        for key in ("GEMINI_API_KEY", "SARVAM_API_KEY"):
            monkeypatch.setenv(key, "fake" if key in keys else "")
        monkeypatch.setattr(llm, "MODELS", list(models))
        monkeypatch.setattr(llm, "TRANSPORT", httpx2.MockTransport(reply))
        monkeypatch.setattr(llm, "RETRY_WAIT_SECONDS", 0)
        monkeypatch.setattr(llm, "SILENCE_SECONDS", 0.1)
        monkeypatch.setattr(llm, "resting", {})
        monkeypatch.setattr(llm, "slow", {})
        return asked
    return setup


def ask(system="system", contents=(), tools=(), **options):
    async def go():
        return [event async for event in llm.stream(system, list(contents), list(tools), **options)]
    return asyncio.run(go())


def names(asked):
    return [model for model, _ in asked]


def test_streams_text_and_returns_all_parts(provider):
    asked = provider(sse(TEXT))
    events = ask()
    assert events[:2] == [("text", "Hel"), ("text", "lo")]
    kind, parts = events[-1]
    assert kind == "parts" and "".join(p["text"] for p in parts) == "Hello"
    assert parts[-1]["thoughtSignature"] == "sig"  # Gemini needs its signature back
    assert asked[0][0] == GEMINI_1


def test_function_call_is_kept_exactly(provider):
    call = {"functionCall": {"name": "view_cart", "args": {}, "id": "1"}, "thoughtSignature": "sig"}
    provider(sse([call]))
    assert ask() == [("parts", [call])]


# ---------- Moving to the next model ----------

@pytest.mark.parametrize("status", [500, 503])
def test_busy_waits_once_then_uses_the_backup(provider, status):
    asked = provider(httpx2.Response(status), httpx2.Response(status), sse(TEXT))
    assert ask()[0] == ("text", "Hel")
    assert names(asked) == [GEMINI_1, GEMINI_1, GEMINI_2]


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404])
def test_a_model_we_may_not_use_is_not_tried_twice(provider, status):
    asked = provider(httpx2.Response(status), httpx2.Response(status), sarvam_sse({"content": "Hi"}))
    assert ask()[0] == ("text", "Hi")
    assert names(asked) == [GEMINI_1, GEMINI_2, SARVAM]


def test_a_minute_limit_does_not_waste_a_retry(provider, monkeypatch):
    asked = provider(limit(PER_MINUTE), sse(TEXT), sse(TEXT), sse(TEXT))
    clock = [1000.0]
    monkeypatch.setattr(llm, "now", lambda: clock[0])
    ask()
    clock[0] += 33
    ask()  # Google said 34 seconds, so the first model still rests
    clock[0] += 2
    ask()
    assert names(asked) == [GEMINI_1, GEMINI_2, GEMINI_2, GEMINI_1]


def test_a_daily_limit_skips_the_model_until_midnight_in_california(provider, monkeypatch):
    asked = provider(limit(PER_DAY), sse(TEXT), sse(TEXT), sse(TEXT))
    clock = [datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc).timestamp()]
    monkeypatch.setattr(llm, "now", lambda: clock[0])
    ask()
    clock[0] = datetime(2026, 12, 26, 7, 59, tzinfo=timezone.utc).timestamp()  # 13:29 in India
    ask()
    clock[0] = datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc).timestamp()  # 13:30 in India
    ask()
    assert names(asked) == [GEMINI_1, GEMINI_2, GEMINI_2, GEMINI_1]


def test_all_out_gives_one_clear_error_and_the_next_message_asks_nobody(provider):
    asked = provider(limit(PER_DAY), limit(PER_DAY), httpx2.Response(429, headers={"Retry-After": "50"}))
    for _ in range(2):
        with pytest.raises(llm.LLMError):
            ask()
    assert names(asked) == [GEMINI_1, GEMINI_2, SARVAM]


def test_a_model_without_a_key_is_skipped(provider):
    asked = provider(httpx2.Response(403), httpx2.Response(403), keys=["GEMINI_API_KEY"])
    with pytest.raises(llm.LLMError):
        ask()
    assert names(asked) == [GEMINI_1, GEMINI_2]


def test_sarvam_only_never_asks_gemini(provider):
    asked = provider(httpx2.Response(503), sarvam_sse({"content": "Hi"}), models=[SARVAM])
    assert ask()[0] == ("text", "Hi")
    assert names(asked) == [SARVAM, SARVAM]


@pytest.mark.parametrize("setting, models", [
    ("", [SARVAM, GEMINI_1, GEMINI_2]), ("sarvam-105b", [SARVAM]), (" sarvam-105b , gemini-3.5-flash-lite", [SARVAM, GEMINI_1]),
])
def test_the_setting_picks_the_models(setting, models):
    assert llm.read_models(setting) == models


# ---------- A model that hangs ----------

async def hangs():
    """No answer at all."""
    await asyncio.sleep(30)


def stops_after(*parts):
    """The answer starts, and then nothing more comes."""
    async def body():
        yield sse(parts).content
        await asyncio.sleep(30)
    return lambda: httpx2.Response(200, content=body())


THINKING = {"text": "hm", "thought": True}


@pytest.mark.parametrize("silent", [hangs, stops_after(THINKING)])
def test_a_silent_model_is_left_at_once_without_a_retry(provider, silent):
    asked = provider(silent, sse(TEXT))
    start = time.monotonic()
    assert ask()[0] == ("text", "Hel")
    assert names(asked) == [GEMINI_1, GEMINI_2]
    assert time.monotonic() - start < 1


def test_the_limit_is_five_seconds():
    assert llm.SILENCE_SECONDS == 5


def test_a_slow_model_is_skipped_for_two_minutes(provider, monkeypatch):
    asked = provider(hangs, sse(TEXT), sse(TEXT), sse(TEXT))
    clock = [1000.0]
    monkeypatch.setattr(llm, "now", lambda: clock[0])
    ask()
    clock[0] += 119
    ask()
    clock[0] += 2
    ask()
    assert names(asked) == [GEMINI_1, GEMINI_2, GEMINI_2, GEMINI_1]


def test_a_slow_model_is_still_asked_if_there_is_no_other(provider):
    asked = provider(hangs, sarvam_sse({"content": "Hi"}), models=[SARVAM])
    with pytest.raises(llm.LLMError):
        ask()
    assert ask()[0] == ("text", "Hi")
    assert names(asked) == [SARVAM, SARVAM]


def test_half_an_answer_is_not_followed_by_a_second_one(provider):
    provider(stops_after({"text": "Hel"}), sse(TEXT))
    with pytest.raises(llm.LLMError):
        ask()


# ---------- Bad answers ----------

def test_a_tool_call_written_as_text_is_never_shown(provider):
    provider(sse([{"text": "<function_call>place_order</function_call>"}]), sse(TEXT))
    assert ask()[0] == ("text", "Hel")


def test_empty_answer_is_tried_again(provider):
    provider(sse([{"text": ""}]), sse(TEXT))
    assert ask()[0] == ("text", "Hel")


def test_errors_never_contain_the_key(provider):
    provider(*[httpx2.Response(400, text="bad key fake")] * 3)
    with pytest.raises(llm.LLMError) as error:
        ask()
    assert "fake" not in str(error.value)


def test_tools_can_be_switched_off(provider):
    asked = provider(sse(TEXT))
    ask(allow_tools=False)
    assert asked[0][1]["toolConfig"]["functionCallingConfig"]["mode"] == "NONE"


def test_every_retry_is_logged_without_the_key(provider, caplog):
    provider(httpx2.Response(503), sse(TEXT))
    ask()
    assert f"{GEMINI_1}: busy (503)" in caplog.text and "fake" not in caplog.text


@pytest.mark.parametrize("status", [400, 401])
def test_a_refused_key_is_never_logged(provider, caplog, status):
    provider(httpx2.Response(status, text="API key fake is not valid"), sse(TEXT))
    ask()
    assert str(status) in caplog.text and "fake" not in caplog.text


def test_the_time_of_every_model_call_is_logged(provider, caplog):
    caplog.set_level("INFO", logger="cravegenie")
    provider(hangs, sse(TEXT))
    ask(contents=[{"role": "user", "parts": [{"text": "my secret wish"}]}])
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("time ")]
    assert [line.split(" ")[1:3] for line in lines] == [["model", GEMINI_1], ["model", GEMINI_2]]
    assert re.search(r"\d\.\d\d s", lines[1]) and "secret" not in caplog.text


def test_reports_tokens_including_thinking(provider):
    usage = {"promptTokenCount": 100, "candidatesTokenCount": 5, "thoughtsTokenCount": 3}
    chunk = {"candidates": [{"content": {"parts": [{"text": "Hi"}]}}], "usageMetadata": usage}
    provider(httpx2.Response(200, text=f"data: {json.dumps(chunk)}\n\n"))
    assert ("usage", {"model": GEMINI_1, "input_tokens": 100, "output_tokens": 8}) in ask()


# ---------- Sarvam speaks another format ----------

TOOLS = [{"name": "view_cart", "description": "Show the cart", "parametersJsonSchema": {"type": "object", "properties": {}}}]
HISTORY = [
    {"role": "user", "parts": [{"text": "two dosas"}]},
    {"role": "model", "parts": [
        {"text": "Let me look."},
        {"functionCall": {"name": "view_cart", "args": {}}, "thoughtSignature": "secret-sig"},
        {"functionCall": {"name": "add_to_cart", "args": {"dish_id": "D0001"}, "id": "x"}}]},
    {"role": "user", "parts": [
        {"functionResponse": {"name": "view_cart", "response": {"total": 0}}},
        {"functionResponse": {"name": "add_to_cart", "id": "x", "response": {"total": 343}}}]},
]


def test_messages_and_tools_are_converted_for_sarvam():
    _, _, body = sarvam.request(SARVAM, "rules", HISTORY, TOOLS, allow_tools=True)
    system, user, assistant, first, second = body["messages"]
    assert system == {"role": "system", "content": "rules"} and user == {"role": "user", "content": "two dosas"}
    assert assistant["content"] == "Let me look."
    assert [c["function"]["name"] for c in assistant["tool_calls"]] == ["view_cart", "add_to_cart"]
    assert json.loads(assistant["tool_calls"][1]["function"]["arguments"]) == {"dish_id": "D0001"}  # a JSON text, not an object
    assert [first["tool_call_id"], second["tool_call_id"]] == [c["id"] for c in assistant["tool_calls"]]
    assert first["role"] == "tool" and json.loads(second["content"]) == {"total": 343}
    assert body["tools"] == [{"type": "function", "function": {
        "name": "view_cart", "description": "Show the cart", "parameters": {"type": "object", "properties": {}}}}]
    assert body["tool_choice"] == "auto"
    assert "secret-sig" not in json.dumps(body) and "thoughtSignature" not in json.dumps(body)


def test_sarvam_tools_can_be_switched_off():
    assert sarvam.request(SARVAM, "rules", HISTORY, TOOLS, allow_tools=False)[2]["tool_choice"] == "none"


def test_a_sarvam_tool_call_in_pieces_becomes_our_format(provider):
    provider(sarvam_sse(
        {"role": "assistant"}, {"reasoning_content": "The user wants"},
        {"tool_calls": [{"index": 0, "id": "a", "function": {"name": "search_restaurants", "arguments": ""}}]},
        {"tool_calls": [{"index": 0, "function": {"arguments": "{\"query\":"}}]},
        {"tool_calls": [{"index": 0, "function": {"arguments": "\"dosa\"}"}}]},
        {"tool_calls": [{"index": 1, "id": "b", "function": {"name": "view_cart", "arguments": ""}}]},
        usage={"prompt_tokens": 99, "completion_tokens": 126, "prompt_tokens_details": {"cached_tokens": 96}}), models=[SARVAM])
    assert ask() == [
        ("usage", {"model": SARVAM, "input_tokens": 99, "output_tokens": 126, "cached_tokens": 96}),
        ("parts", [{"functionCall": {"name": "search_restaurants", "args": {"query": "dosa"}, "id": "a"}},
                   {"functionCall": {"name": "view_cart", "args": {}, "id": "b"}}])]


def test_sarvam_text_is_streamed_without_its_thinking(provider):
    provider(sarvam_sse({"reasoning_content": "hmm"}, {"content": "नम"}, {"content": "स्ते"}), models=[SARVAM])
    assert ask() == [("text", "नम"), ("text", "स्ते"), ("parts", [{"text": "नम"}, {"text": "स्ते"}])]


def test_empty_lines_at_the_start_are_not_shown(provider):
    provider(sarvam_sse({"content": "\n"}, {"content": "\n\nHi"}, {"content": "\nyou"}), models=[SARVAM])
    assert [text for kind, text in ask() if kind == "text"] == ["Hi", "\nyou"]


def test_a_broken_sarvam_tool_call_is_tried_again(provider):
    broken = {"tool_calls": [{"index": 0, "id": "a", "function": {"name": "view_cart", "arguments": "{\"a\":"}}]}
    provider(sarvam_sse(broken), sarvam_sse({"content": "Hi"}), models=[SARVAM])
    assert ask()[0] == ("text", "Hi")


def test_gemini_accepts_a_tool_call_that_another_model_made():
    contents = gemini.request(GEMINI_1, "rules", HISTORY, TOOLS, allow_tools=True)[2]["contents"]
    calls = [part for part in contents[1]["parts"] if "functionCall" in part]
    assert calls[0]["thoughtSignature"] == "secret-sig"  # its own signature is never touched
    foreign = [{"role": "model", "parts": [{"functionCall": {"name": "place_order", "args": {}}}]}]
    sent = gemini.request(GEMINI_1, "rules", foreign, TOOLS, allow_tools=True)[2]["contents"]
    assert sent[0]["parts"][0]["thoughtSignature"] == gemini.NO_SIGNATURE
    assert "thoughtSignature" not in foreign[0]["parts"][0]  # the saved history is not changed
