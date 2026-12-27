"""live_speech.py against a pretend Sarvam. No real call is made."""
import array
import asyncio
import json
import random

import pytest
from starlette.websockets import WebSocketDisconnect

from app import live_speech, speech, spending
from app.db import transaction

SITE = {"origin": "http://localhost:3000"}
HALF = 16_000  # bytes in half a second


def sound(seconds, loudness):
    noise = random.Random(1)
    return array.array("h", (int(noise.gauss(0, 1) * loudness) for _ in range(int(seconds * 16_000)))).tobytes()


SPEECH = sound(0.5, 100) + sound(1, 4000) + sound(0.5, 100)  # 2 seconds


class PretendSarvam:
    """Says one partial text for the first sound, and the final text after the end."""

    def __init__(self, partial, final, problem=None):
        self.partial, self.final, self.problem = partial, final, problem
        self.got, self.events, self.answers = bytearray(), [], asyncio.Queue()
        self.closed = False

    async def __aenter__(self):
        if self.problem == "no connection":
            raise OSError("refused")
        return self

    async def __aexit__(self, *_):
        self.closed = True

    async def send(self, message):
        if isinstance(message, bytes):
            if not self.got:
                self.say("transcript.partial", text=self.partial)
            self.got += message
            return
        self.events.append(json.loads(message)["event"])
        if self.events[-1] == "end":
            if self.problem == "error":
                self.say("error", is_fatal=True, code="x", message="secret details")
            for text in self.final:
                self.say("transcript.final", text=text)
            self.say("session.end", audio_duration_s=2.0)

    def say(self, event, **details):
        self.answers.put_nowait(json.dumps({"event": event, **details}))

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.answers.get()


@pytest.fixture
def sarvam(monkeypatch):
    def setup(partial="do masala", *final, problem=None):
        pretend = PretendSarvam(partial, final, problem)
        asked = []

        def connect(url, **options):
            asked.append((url, options))
            return pretend
        monkeypatch.setenv("SARVAM_API_KEY", "fake")
        monkeypatch.setattr(live_speech, "connect", connect)
        pretend.asked = asked
        return pretend
    return setup


def token(user):
    return user.headers["Authorization"].removeprefix("Bearer ")


def talk(client, user, recording=SPEECH, end=True, **hello):
    """Send a recording in pieces of 100 ms. Returns every answer."""
    answers = []
    with client.websocket_connect("/api/voice/live", headers=SITE) as socket:
        socket.send_json({"token": token(user), **hello})
        for i in range(0, len(recording), 3200):
            socket.send_bytes(recording[i:i + 3200])
        if end:
            socket.send_json({"end": True})
        try:
            while True:
                answer = socket.receive_json()
                for key in ("timing", "complete"):  # see test_round7.py
                    answer.pop(key, None)
                answers.append(answer)
        except WebSocketDisconnect:
            return answers


def used(user):
    with transaction() as conn:
        row = conn.execute("SELECT v.seconds FROM voice_usage v JOIN tokens t ON t.user_id = v.user_id "
                           "JOIN users u ON u.id = v.user_id WHERE u.id = %s", (user.get("/api/me").json()["id"],)).fetchone()
        return row["seconds"] if row else 0


def test_words_come_while_the_person_speaks_and_the_text_once(client, make_user, sarvam):
    pretend = sarvam("do masala", "दो मसाला डोसा")
    answers = talk(client, make_user())
    assert answers == [{"type": "partial", "text": "do masala"},
                       {"type": "heard", "text": "दो मसाला डोसा", "clear": True, "understood": "2 Masala Dosa"}]
    assert bytes(pretend.got) == SPEECH and pretend.events == ["speech_start", "speech_end", "end"] and pretend.closed


def test_the_key_stays_on_our_server_and_the_settings_are_right(client, make_user, sarvam):
    pretend = sarvam("", "yes")
    answers = talk(client, make_user())
    url, options = pretend.asked[0]
    assert "fake" not in url and options["additional_headers"] == {"Api-Subscription-Key": "fake"} and "fake" not in str(answers)
    for setting in ("model=saaras%3Av4", "mode=codemix", "language_code=auto", "sample_rate=16000", "endpointing=manual"):
        assert setting in url


@pytest.mark.parametrize("hello", [{"token": "wrong"}, {}, {"token": 5}, []])
def test_nobody_talks_without_a_login(client, sarvam, hello):
    pretend = sarvam("", "yes")
    with client.websocket_connect("/api/voice/live", headers=SITE) as socket:
        socket.send_json(hello)
        assert socket.receive_json()["type"] == "error"
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()
    assert pretend.asked == []


def test_another_website_cannot_use_it(client, sarvam):
    sarvam("", "yes")
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/voice/live", headers={"origin": "https://evil.example"}):
        pass


def test_noise_is_never_an_order(client, make_user, sarvam):
    sarvam("", "haan")  # a speech model can invent a yes for a silent recording
    assert talk(client, make_user(), sound(2, 100))[-1] == {"type": "heard", "text": "", "clear": False, "understood": ""}


def test_a_yes_while_genie_speaks_does_not_count_but_an_order_does(client, make_user, sarvam):
    user = make_user()
    sarvam("", "haan")
    assert talk(client, user, interrupted=True)[-1]["clear"] is False
    sarvam("", "haan")
    assert talk(client, user)[-1]["text"] == "haan"
    sarvam("", "ek dosa")
    assert talk(client, user, interrupted=True)[-1]["text"] == "ek dosa"


def test_only_the_seconds_that_sarvam_gets_are_counted(client, make_user, sarvam):
    user = make_user()
    sarvam("", "yes")
    talk(client, user, SPEECH + sound(0.2, 100))
    assert used(user) == 3  # 2.2 seconds, and each second that has begun counts


def test_the_daily_limit_of_one_user_stops_it(client, make_user, sarvam, monkeypatch):
    monkeypatch.setattr(speech, "SECONDS_PER_DAY", 1)
    user, pretend = make_user(), sarvam("", "yes")
    answers = talk(client, user)
    assert answers[-1]["type"] == "error" and "limit" in answers[-1]["message"]
    assert len(pretend.got) <= 2 * HALF and pretend.closed and used(user) == 1


def test_the_limit_of_all_users_stops_it_too(client, make_user, sarvam, monkeypatch):
    monkeypatch.setattr(spending, "limit", lambda what: 0)
    pretend = sarvam("", "yes")
    assert talk(client, make_user())[-1]["type"] == "error" and not pretend.got


def test_after_25_seconds_it_ends_by_itself(client, make_user, sarvam):
    pretend = sarvam("", "ek dosa")
    answers = talk(client, make_user(), SPEECH * 14, end=False)
    assert answers[-1]["text"] == "ek dosa" and len(pretend.got) <= 25 * 2 * HALF


@pytest.mark.parametrize("problem", ["no connection", "error"])
def test_a_problem_at_sarvam_is_told_without_details(client, make_user, sarvam, problem, caplog):
    sarvam("", problem=problem)
    answers = talk(client, make_user())
    assert answers[-1]["type"] == "error" and "secret" not in str(answers) and "masala" not in caplog.text


def test_when_the_person_leaves_the_connection_to_sarvam_is_closed(client, make_user, sarvam):
    pretend = sarvam("do", "yes")
    with client.websocket_connect("/api/voice/live", headers=SITE) as socket:
        socket.send_json({"token": token(make_user())})
        socket.send_bytes(SPEECH[:3200])
        socket.receive_json()
    assert pretend.closed and "end" not in pretend.events


@pytest.mark.parametrize("text, line", [
    ("दो मसाला डोसा", "2 Masala Dosa"), ("मेरे लिए 1 मसाला डोसा, 1 नहीं 2 मसाला डोसा।", "2 Masala Dosa"), ("one dosa, no sorry, two dosa", "2 Dosa"), ("2 masala dosa and 1 vada pav", "2 Masala Dosa, 1 Vada Pav"),
    ("masala dosa", ""), ("haan", ""), ("make it 3", ""), ("2 or 3 dosa", ""), ("250 के अंदर मसाला डोसा", ""), ("do you have dosa?", "")])
def test_understood_shows_a_dish_only_with_a_clear_number(text, line):
    assert live_speech.understood(text) == line
