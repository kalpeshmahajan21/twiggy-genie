"""speech.py against a pretend Sarvam. No real call is made."""
import array
import base64
import io
import json
import random
import wave

import httpx2
import pytest

from app import speech
from app.db import transaction

RATE = 16000


def wav(*sounds):
    """Make a recording from pieces of (seconds, loudness)."""
    noise = random.Random(1)
    samples = array.array("h")
    for seconds, loudness in sounds:
        samples.extend(int(noise.gauss(0, 1) * loudness) for _ in range(int(seconds * RATE)))
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(samples.tobytes())
    return file.getvalue()


SPEECH = wav((0.4, 100), (1, 4000), (0.8, 100))


@pytest.fixture
def sarvam(monkeypatch):
    """Give the pretend answers in order. Returns the list of (path, body) that were asked."""
    def setup(*answers):
        asked, answers = [], list(answers)

        def reply(request):
            asked.append((request.url.path, request.content))
            assert request.headers["api-subscription-key"] == "fake"
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setenv("SARVAM_API_KEY", "fake")
        monkeypatch.setattr(speech, "TRANSPORT", httpx2.MockTransport(reply))
        return asked
    return setup


def heard(text):
    return httpx2.Response(200, json={"transcript": text, "language_code": "hi-IN"})


def spoken(sound=b"RIFFsound"):
    return httpx2.Response(200, json={"audios": [base64.b64encode(sound).decode()]})


PROBLEMS = [httpx2.Response(429), httpx2.Response(402), httpx2.ReadTimeout("slow"), httpx2.Response(200, json={}),
            httpx2.Response(200, text="?")]


@pytest.fixture
def listen(make_user):
    user = make_user()
    return lambda sound, path="/api/voice/hear": user.post(path, content=sound, headers={"Content-Type": "audio/wav"})


@pytest.mark.parametrize("text", ["मुझे 300 के अंदर 1 मसाला डोसा चाहिए।", "Chicken Biryani under 500", "எனக்கு 1 மசாலா தோசை வேண்டும்."])
def test_writes_down_any_language_without_being_told_which(sarvam, listen, text):
    asked = sarvam(heard(text))
    assert listen(SPEECH).json() == {"text": text, "clear": True}
    path, body = asked[0]
    assert path == "/speech-to-text" and SPEECH in body
    assert b"saaras:v4" in body and b"codemix" in body and b"unknown" in body  # unknown: Sarvam finds the language itself


@pytest.mark.parametrize("sound", [
    wav((2, 0)), wav((2, 3)), wav((2, 150)), wav((2, 2500)),  # nothing, silence, a quiet room, a fan
    wav((1, 100), (0.04, 9000), (1, 100)),  # one click
])
def test_silence_never_reaches_the_model(sarvam, listen, sound):
    # Real test: for a silent recording another model wrote "ek veg biryani order kijiye". It must never get the chance.
    asked = sarvam()
    assert listen(sound).json() == {"text": "", "clear": False}
    assert asked == []


def test_a_quiet_microphone_is_heard(sarvam, listen):
    sarvam(heard("masala dosa"))
    assert listen(wav((0.4, 15), (1, 4000 / 6 / 4), (0.8, 15))).json()["text"] == "masala dosa"


def test_speech_without_words_is_not_clear(sarvam, listen):
    sarvam(heard("  "))
    assert listen(SPEECH).json() == {"text": "", "clear": False}


@pytest.mark.parametrize("text", ["हाँ।", "Yes.", "हाँ, मंगवा दो।"])
def test_a_yes_spoken_over_genie_does_not_count(sarvam, listen, text):
    # Genie says "yes or no" aloud. The microphone could catch that yes.
    sarvam(heard(text), heard(text))
    assert listen(SPEECH, "/api/voice/hear?interrupted=true").json() == {"text": "", "clear": False}
    assert listen(SPEECH).json()["text"] == text


def test_other_words_spoken_over_genie_count(sarvam, listen):
    sarvam(heard("नहीं, 2 कर दो।"))
    assert listen(SPEECH, "/api/voice/hear?interrupted=true").json() == {"text": "नहीं, 2 कर दो।", "clear": True}


@pytest.mark.parametrize("problem", PROBLEMS)
def test_says_it_clearly_when_sarvam_cannot_hear(sarvam, listen, problem):
    sarvam(problem)
    answer = listen(SPEECH)
    assert answer.status_code == 503 and answer.json()["error"]["code"] == "voice_busy"


def test_refuses_what_is_not_a_short_recording(sarvam, listen):
    asked = sarvam()
    assert listen(b"not a sound").status_code == 400
    assert listen(b"0" * (speech.MAX_BYTES + 1)).status_code == 413
    assert listen(wav((speech.MAX_SECONDS + 1, 4000))).status_code == 413
    assert asked == []


@pytest.mark.parametrize("text, language", [
    ("नमस्ते, 272 रुपये", "hi-IN"), ("Kya main yeh order place kar doon? haan ya nahi", "hi-IN"),
    ("Your order is placed! 272 rupees", "en-IN"),
])
def test_speaks_an_answer(sarvam, make_user, text, language):
    asked = sarvam(spoken())
    answer = make_user().post("/api/voice/speak", json={"text": text})
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "audio/mpeg"
    assert answer.content == b"RIFFsound"
    path, body = asked[0]
    body = json.loads(body)
    assert path == "/text-to-speech"
    assert (body["text"], body["language_code"], body["speaker"]) == (text, language, "ritu_hi_customer_warm")


@pytest.mark.parametrize("problem", PROBLEMS)
def test_when_sarvam_cannot_speak_the_website_is_told(sarvam, make_user, problem):
    sarvam(problem)
    assert make_user().post("/api/voice/speak", json={"text": "hi"}).status_code == 503  # the browser's own voice takes over


def test_without_a_key_nothing_is_sent(sarvam, listen, monkeypatch):
    asked = sarvam()
    monkeypatch.setenv("SARVAM_API_KEY", "")
    assert listen(SPEECH).status_code == 503
    assert asked == []


def test_listening_has_a_daily_limit_for_each_user(sarvam, make_user, monkeypatch):
    monkeypatch.setattr(speech, "SECONDS_PER_DAY", 5)  # SPEECH is 2.2 seconds, so 3 are counted
    asked = sarvam(heard("one"), heard("other user"))
    first, second = make_user(), make_user()
    hear = lambda user: user.post("/api/voice/hear", content=SPEECH)
    assert hear(first).status_code == 200
    refused = hear(first)
    assert refused.status_code == 429 and refused.json()["error"]["code"] == "voice_limit"
    assert hear(second).status_code == 200
    assert len(asked) == 2


def test_speaking_has_a_daily_limit_for_each_user(sarvam, make_user, monkeypatch):
    monkeypatch.setattr(speech, "LETTERS_PER_DAY", 10)
    sarvam(spoken(), spoken())
    first, second = make_user(), make_user()
    say = lambda user, text: user.post("/api/voice/speak", json={"text": text}).status_code
    assert say(first, "12345678") == 200
    assert say(first, "123") == 429
    assert say(second, "123") == 200


def test_a_new_day_starts_at_zero(sarvam, make_user, monkeypatch):
    monkeypatch.setattr(speech, "LETTERS_PER_DAY", 5)
    sarvam(spoken(), spoken())
    user = make_user()
    say = lambda: user.post("/api/voice/speak", json={"text": "12345"}).status_code
    assert [say(), say()] == [200, 429]
    with transaction() as conn:
        conn.execute("UPDATE voice_usage SET day = day - 1")
    assert say() == 200


def test_voice_needs_a_login(client):
    assert client.post("/api/voice/hear", content=SPEECH).status_code == 401
    assert client.post("/api/voice/speak", json={"text": "hi"}).status_code == 401


def test_the_time_of_hearing_and_speaking_is_logged_without_the_words(sarvam, listen, make_user, caplog):
    caplog.set_level("INFO", logger="cravegenie")
    sarvam(heard("my secret wish"), spoken())
    listen(SPEECH)
    make_user().post("/api/voice/speak", json={"text": "my secret wish"})
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("time ")]
    assert [line.split()[1] for line in lines] == ["hearing", "speaking"]
    assert "secret" not in caplog.text and "fake" not in caplog.text
