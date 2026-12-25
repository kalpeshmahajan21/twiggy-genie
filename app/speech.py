"""Speech to text and text to speech, in any language. To change the provider, edit this file."""
import array
import base64
import io
import json
import logging
import math
import os
import wave

import httpx2

from app.errors import ServiceError

HEAR_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"]  # in our test the first one was better with Tamil
SPEAK_MODELS = ["gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts"]  # the free plan allows about 3 a minute for each
VOICE = "Kore"
API = "https://generativelanguage.googleapis.com/v1beta"
TIMEOUT_SECONDS = 12
MAX_BYTES = 1_000_000  # about 30 seconds of sound
TRANSPORT = None  # tests put a pretend Gemini here

HEAR_PROMPT = """Write down exactly what the person says. They are ordering food in India, in any language or a mix of languages.
- Write Hindi words in Devanagari and English words in English letters. Write other languages in their own script.
- Never translate. Write numbers as digits.
- Do not add, guess or complete anything. If there is no speech, or you cannot understand it, set clear to false."""
HEAR_ANSWER = {"type": "OBJECT", "required": ["text", "clear"],
               "properties": {"text": {"type": "STRING"}, "clear": {"type": "BOOLEAN"}}}
NOT_CLEAR = {"text": "", "clear": False}

log = logging.getLogger("cravegenie")


def has_speech(recording):
    """True if something is clearly louder than the background for a moment.

    This check is needed: for a silent recording the model invents an order."""
    try:
        with wave.open(io.BytesIO(recording)) as sound:
            if sound.getnchannels() != 1 or sound.getsampwidth() != 2:
                raise ValueError("not 16 bit mono")
            piece = sound.getframerate() // 50  # samples in 20 milliseconds
            samples = array.array("h", sound.readframes(sound.getnframes()))
    except (wave.Error, EOFError, ValueError):
        raise ServiceError("bad_recording", "This is not a recording we can read.", 400) from None
    loudness = sorted(math.sqrt(sum(s * s for s in samples[i:i + piece]) / piece)
                      for i in range(0, len(samples) - piece, piece))
    if not loudness:
        return False
    background = loudness[len(loudness) // 10]
    loud_pieces = [piece for piece in loudness if piece > max(300, 3 * background)]
    return len(loud_pieces) >= 8  # 0.16 seconds. "हाँ" is longer, a click is shorter


async def ask_first_free(models, make_request, read_answer):
    """Ask the models in order until one gives an answer we can read."""
    headers = {"x-goog-api-key": os.environ.get("GEMINI_API_KEY", "")}
    async with httpx2.AsyncClient(timeout=TIMEOUT_SECONDS, transport=TRANSPORT) as http:
        for model in models:
            path, body = make_request(model)
            try:
                response = await http.post(f"{API}/{path}", json=body, headers=headers)
                if response.status_code == 200:
                    return read_answer(response.json())
                log.warning("Speech model %s answered %s", model, response.status_code)
            except (httpx2.TransportError, ValueError, LookupError, TypeError) as error:
                log.warning("Speech model %s failed: %s", model, type(error).__name__)
    return None


async def hear(recording):
    """What the person said, as {"text", "clear"}. Unclear speech has no text, so it can never be a yes."""
    if len(recording) > MAX_BYTES:
        raise ServiceError("too_long", "This recording is too long.", 413)
    if not has_speech(recording):
        return NOT_CLEAR

    def make_request(model):
        sound = {"mimeType": "audio/wav", "data": base64.b64encode(recording).decode()}
        return f"models/{model}:generateContent", {
            "contents": [{"parts": [{"text": HEAR_PROMPT}, {"inlineData": sound}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": HEAR_ANSWER}}

    def read_answer(answer):
        heard = json.loads(answer["candidates"][0]["content"]["parts"][-1]["text"])
        text = heard["text"].strip()
        return {"text": text, "clear": True} if heard["clear"] is True and text else NOT_CLEAR

    heard = await ask_first_free(HEAR_MODELS, make_request, read_answer)
    if heard is None:
        raise ServiceError("voice_busy", "I cannot listen right now. Please type your message.", 503)
    return heard


async def speak(text):
    """The text as a WAV sound."""
    def make_request(model):
        return "interactions", {
            "model": model, "store": False,
            "input": [{"type": "user_input", "content": [{"type": "text", "text": text}]}],
            "response_format": {"type": "audio"}, "generation_config": {"speech_config": [{"voice": VOICE}]}}

    def read_answer(answer):
        sounds = [part for step in answer["steps"] for part in step.get("content", []) if part["type"] == "audio"]
        return base64.b64decode(sounds[-1]["data"])

    sound = await ask_first_free(SPEAK_MODELS, make_request, read_answer)
    if sound is None:
        raise ServiceError("voice_busy", "The voice is busy.", 503)  # the website then uses the browser's voice
    return sound
