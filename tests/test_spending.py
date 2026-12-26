"""One daily limit in rupees for all users together, and a limit for new demo users. No real call is made."""
import json
from concurrent.futures import ThreadPoolExecutor

import httpx2
import pytest

from app import llm, speech, spending, users
from app.db import transaction
from tests.conftest import error_code
from tests.test_llm import GEMINI_1, GEMINI_2, SARVAM, TEXT, ask, hangs, names, provider, sarvam_sse, sse  # noqa: F401
from tests.test_speech import SPEECH, heard, sarvam, spoken  # noqa: F401

USAGE = {"prompt_tokens": 100_000, "completion_tokens": 40_000, "prompt_tokens_details": {"cached_tokens": 0}}  # Rs 1 + Rs 1


@pytest.fixture(autouse=True)
def nothing_spent_yet():
    with transaction() as conn:
        conn.execute("DELETE FROM spending")


def spent(what):
    with transaction() as conn:
        row = conn.execute("SELECT rupees FROM spending WHERE what = %s", (what,)).fetchone()
    return float(row["rupees"]) if row else 0


def say(user, text):
    return user.post("/api/voice/speak", json={"text": text})


# ---------- Voice ----------

def test_the_website_knows_before_the_first_word_if_our_voice_works(make_user, sarvam, monkeypatch):  # noqa: F811
    user, asked = make_user(), sarvam()
    ready = lambda: user.get("/api/voice/status").json()["ready"]
    assert ready() is True
    spending.add("voice", 4.8)  # not enough for one more sentence and its answer
    assert ready() is False
    monkeypatch.setenv("VOICE_RUPEES_PER_DAY", "20")
    assert ready() is True
    monkeypatch.setattr(speech, "LETTERS_PER_DAY", 0)  # the user's own limit
    assert ready() is False
    monkeypatch.undo()
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    assert ready() is False
    assert asked == []  # asking costs nothing


def test_the_voice_status_needs_a_login(client):
    assert client.get("/api/voice/status").status_code == 401


def test_the_defaults_are_5_and_3_rupees(monkeypatch):
    for name in ("VOICE_RUPEES_PER_DAY", "SARVAM_CHAT_RUPEES_PER_DAY"):
        monkeypatch.delenv(name, raising=False)
    assert spending.limit("voice") == 5 and spending.limit("chat") == 3


def test_the_limits_are_settings(monkeypatch):
    monkeypatch.setenv("VOICE_RUPEES_PER_DAY", "7.5")
    monkeypatch.setenv("SARVAM_CHAT_RUPEES_PER_DAY", "0")
    assert spending.limit("voice") == 7.5 and spending.limit("chat") == 0
    monkeypatch.setenv("VOICE_RUPEES_PER_DAY", "")  # empty in Render means the default
    assert spending.limit("voice") == 5


def test_all_users_share_the_voice_limit(sarvam, make_user, monkeypatch):
    monkeypatch.setenv("VOICE_RUPEES_PER_DAY", "0.04")  # 20 letters
    asked = sarvam(spoken(), spoken())
    assert say(make_user(), "12345678").status_code == 200
    assert say(make_user(), "12345678").status_code == 200
    refused = say(make_user(), "12345678")
    assert refused.status_code == 429 and error_code(refused) == "voice_limit"  # then the website uses the browser's voice
    assert make_user().post("/api/voice/hear", content=SPEECH).status_code == 429  # listening and speaking share it too
    assert len(asked) == 2


def test_the_price_of_voice(sarvam, make_user):
    sarvam(spoken(), heard("hi"))
    say(make_user(), "x" * 1000)
    assert spent("voice") == pytest.approx(2)  # Rs 2 for 1,000 letters
    make_user().post("/api/voice/hear", content=SPEECH)
    assert spent("voice") == pytest.approx(2 + 3 * 0.49 / 60)  # Rs 0.49 for a minute


def test_many_at_the_same_moment_do_not_get_around_the_voice_limit(monkeypatch):
    monkeypatch.setenv("VOICE_RUPEES_PER_DAY", "1")

    def reserve(_):
        with transaction() as conn:
            return spending.reserve(conn, "voice", 0.25)
    with ThreadPoolExecutor(12) as pool:
        allowed = list(pool.map(reserve, range(12)))
    assert allowed.count(True) == 4


def test_a_refused_user_loses_nothing_of_the_own_limit(sarvam, make_user, monkeypatch):
    monkeypatch.setenv("VOICE_RUPEES_PER_DAY", "0")
    sarvam(spoken())
    user = make_user()
    assert say(user, "hello").status_code == 429
    with transaction() as conn:
        assert conn.execute("SELECT count(*) AS n FROM voice_usage WHERE user_id = %s", (user.get("/api/me").json()["id"],)).fetchone()["n"] == 0


def test_a_new_day_starts_with_new_money(sarvam, make_user, monkeypatch):
    monkeypatch.setenv("VOICE_RUPEES_PER_DAY", "0.02")
    sarvam(spoken(), spoken())
    assert [say(make_user(), "1234567890").status_code for _ in range(2)] == [200, 429]
    with transaction() as conn:
        conn.execute("UPDATE spending SET day = day - 1")
    assert say(make_user(), "1234567890").status_code == 200


# ---------- Chat with Sarvam ----------

def test_the_price_of_a_chat_call(provider):
    provider(sarvam_sse({"content": "Hi"}, usage=USAGE), models=[SARVAM])
    ask()
    assert spent("chat") == pytest.approx(2)


def test_gemini_costs_nothing(provider):
    provider(sse(TEXT))
    ask()
    assert spent("chat") == 0


def test_when_the_chat_money_is_used_up_gemini_answers(provider, monkeypatch):
    monkeypatch.setenv("SARVAM_CHAT_RUPEES_PER_DAY", "3")
    answer = lambda: sarvam_sse({"content": "Hi"}, usage=USAGE)
    asked = provider(answer(), answer(), sse(TEXT), models=[SARVAM, GEMINI_1, GEMINI_2])
    for _ in range(3):
        ask()
    assert names(asked) == [SARVAM, SARVAM, GEMINI_1]


def test_without_gemini_the_limit_still_holds(provider, monkeypatch):
    monkeypatch.setenv("SARVAM_CHAT_RUPEES_PER_DAY", "0")
    asked = provider(models=[SARVAM])
    with pytest.raises(llm.LLMError):
        ask()
    assert asked == []


def test_a_call_that_never_tells_its_price_is_estimated(provider):
    provider(hangs, sse(TEXT), models=[SARVAM, GEMINI_1])
    ask(system="x" * 30_000)
    assert spent("chat") == pytest.approx(0.1, rel=0.2)  # about 10,000 tokens


def test_a_refused_call_costs_nothing(provider):
    provider(httpx2.Response(402), sse(TEXT), models=[SARVAM, GEMINI_1])
    ask()
    assert spent("chat") == 0


# ---------- Sarvam first, and Gemini takes over ----------

def test_sarvam_is_the_first_model():
    assert llm.read_models("") == [SARVAM, GEMINI_1, GEMINI_2]


@pytest.mark.parametrize("problems", [
    [httpx2.Response(402)], [httpx2.Response(401)], [httpx2.Response(403)], [httpx2.Response(429)], [hangs],
    [httpx2.Response(503)] * 2, [httpx2.ConnectError("down")] * 2,
])
def test_gemini_takes_over_in_the_same_message(provider, problems):
    def fail(problem):
        def answer():
            if isinstance(problem, Exception):
                raise problem
            return problem
        return problem if problem is hangs else answer
    asked = provider(*map(fail, problems), sse(TEXT), models=[SARVAM, GEMINI_1, GEMINI_2])
    assert ask()[0] == ("text", "Hel")
    assert names(asked) == [SARVAM] * len(problems) + [GEMINI_1]


def test_without_credit_sarvam_is_not_asked_again_for_10_minutes(provider, monkeypatch):
    asked = provider(httpx2.Response(402), sse(TEXT), sse(TEXT), sarvam_sse({"content": "Hi"}), models=[SARVAM, GEMINI_1])
    clock = [1000.0]
    monkeypatch.setattr(llm, "now", lambda: clock[0])
    ask()
    clock[0] += 599
    ask()
    clock[0] += 2
    ask()
    assert names(asked) == [SARVAM, GEMINI_1, GEMINI_1, SARVAM]


def test_gemini_can_continue_in_the_middle_of_an_order(provider):
    """Sarvam already called a tool. Then its credit ends, and Gemini gets the whole conversation."""
    history = [{"role": "user", "parts": [{"text": "a dosa"}]},
               {"role": "model", "parts": [{"functionCall": {"name": "view_cart", "args": {}, "id": "a"}}]},
               {"role": "user", "parts": [{"functionResponse": {"id": "a", "name": "view_cart", "response": {"total": 0}}}]}]
    asked = provider(httpx2.Response(402), sse(TEXT), models=[SARVAM, GEMINI_1])
    assert ask(contents=history)[0] == ("text", "Hel")
    assert "view_cart" in json.dumps(asked[1][1]["contents"])


# ---------- New demo users ----------

@pytest.fixture
def demo(client):
    with transaction() as conn:
        conn.execute("DELETE FROM demo_visitors")
    return lambda address, **more: client.post("/api/auth/demo", headers={"CF-Connecting-IP": address, **more})


def test_a_visitor_can_make_10_demo_users_in_an_hour(demo):
    assert [demo("1.1.1.1").status_code for _ in range(users.DEMO_USERS_PER_HOUR)] == [201] * 10
    refused = demo("1.1.1.1")
    assert refused.status_code == 429 and error_code(refused) == "too_many_demos" and "hour" in refused.text
    assert demo("2.2.2.2").status_code == 201
    with transaction() as conn:
        conn.execute("UPDATE demo_visitors SET first_at = first_at - interval '1 hour'")
    assert demo("1.1.1.1").status_code == 201


def test_a_made_up_address_does_not_help(demo):
    codes = [demo("1.1.1.1", **{"X-Forwarded-For": f"9.9.9.{i}"}).status_code for i in range(11)]
    assert codes == [201] * 10 + [429]


def test_the_address_is_not_stored_as_plain_text(demo):
    demo("1.1.1.1")
    with transaction() as conn:
        assert "1.1.1.1" not in str(conn.execute("SELECT * FROM demo_visitors").fetchall())


def test_eval_tokens_have_no_limit(client, demo):
    for _ in range(11):
        demo("1.1.1.1")
    body = {"diet": "veg", "city": "Pune"}
    codes = [client.post("/api/eval/token", json=body, headers={"CF-Connecting-IP": "1.1.1.1"}).status_code for _ in range(30)]
    assert codes == [200] * 30
