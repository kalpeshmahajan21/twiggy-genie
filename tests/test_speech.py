"""speech.py against a pretend Gemini. No real call is made."""
import array
import base64
import io
import json
import random
import wave

import httpx2
import pytest

from app import speech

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
def gemini(monkeypatch):
    """Give the pretend answers in order. Returns the list of (model, body) that were asked."""
    def setup(*answers):
        asked, answers = [], list(answers)

        def reply(request):
            body = json.loads(request.content)
            asked.append((body.get("model") or request.url.path.split("/")[-1].split(":")[0], body))
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setenv("GEMINI_API_KEY", "fake")
        monkeypatch.setattr(speech, "TRANSPORT", httpx2.MockTransport(reply))
        return asked
    return setup


def heard(text, clear=True):
    answer = json.dumps({"text": text, "clear": clear})
    return httpx2.Response(200, json={"candidates": [{"content": {"parts": [{"text": answer}]}}]})


def spoken(sound=b"RIFFsound"):
    audio = {"type": "audio", "mime_type": "audio/wav", "data": base64.b64encode(sound).decode()}
    return httpx2.Response(200, json={"steps": [{"type": "model_output", "content": [audio]}]})


BUSY = httpx2.Response(429)


@pytest.fixture
def listen(make_user):
    user = make_user()
    return lambda sound: user.post("/api/voice/hear", content=sound, headers={"Content-Type": "audio/wav"})


@pytest.mark.parametrize("text", ["मुझे 300 के अंदर एक मसाला डोसा चाहिए", "bhai ek masala dosa order kar do", "எனக்கு ஒரு மசாலா தோசை வேண்டும்"])
def test_writes_down_any_language_without_being_told_which(gemini, listen, text):
    asked = gemini(heard(text))
    assert listen(SPEECH).json() == {"text": text, "clear": True}
    assert base64.b64decode(asked[0][1]["contents"][0]["parts"][1]["inlineData"]["data"]) == SPEECH


@pytest.mark.parametrize("sound", [
    wav((2, 0)), wav((2, 3)), wav((2, 150)), wav((2, 2500)),  # nothing, silence, a quiet room, a fan
    wav((1, 100), (0.04, 9000), (1, 100)),  # one click
])
def test_silence_never_reaches_the_model(gemini, listen, sound):
    # Real test: for a silent recording Gemini wrote "ek veg biryani order kijiye". It must never get the chance.
    asked = gemini()
    assert listen(sound).json() == {"text": "", "clear": False}
    assert asked == []


def test_speech_that_the_model_calls_unclear_gives_no_text(gemini, listen):
    gemini(heard("haan", clear=False))
    assert listen(SPEECH).json() == {"text": "", "clear": False}
    gemini(heard("  "))
    assert listen(SPEECH).json() == {"text": "", "clear": False}


@pytest.mark.parametrize("problem", [BUSY, httpx2.ReadTimeout("slow"), httpx2.Response(200, json={}), httpx2.Response(200, text="?")])
def test_uses_the_second_model_when_the_first_fails(gemini, listen, problem):
    asked = gemini(problem, heard("yes"))
    assert listen(SPEECH).json()["text"] == "yes"
    assert [model for model, _ in asked] == speech.HEAR_MODELS


def test_says_it_clearly_when_no_model_can_hear(gemini, listen):
    gemini(BUSY, BUSY)
    answer = listen(SPEECH)
    assert answer.status_code == 503
    assert "type" in answer.json()["error"]["message"]


def test_refuses_what_is_not_a_short_recording(gemini, listen):
    asked = gemini()
    assert listen(b"not a sound").status_code == 400
    assert listen(b"0" * (speech.MAX_BYTES + 1)).status_code == 413
    assert asked == []


def test_speaks_an_answer(gemini, make_user):
    asked = gemini(spoken())
    answer = make_user().post("/api/voice/speak", json={"text": "नमस्ते"})
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "audio/wav"
    assert answer.content == b"RIFFsound"
    assert asked[0][1]["input"][0]["content"][0]["text"] == "नमस्ते"


def test_speaking_uses_the_second_model_then_gives_up(gemini, make_user):
    user = make_user()
    asked = gemini(BUSY, spoken())
    assert user.post("/api/voice/speak", json={"text": "hi"}).status_code == 200
    assert [model for model, _ in asked] == speech.SPEAK_MODELS
    gemini(BUSY, BUSY)
    assert user.post("/api/voice/speak", json={"text": "hi"}).status_code == 503  # the browser's own voice takes over


def test_voice_needs_a_login(client):
    assert client.post("/api/voice/hear", content=SPEECH).status_code == 401
    assert client.post("/api/voice/speak", json={"text": "hi"}).status_code == 401
