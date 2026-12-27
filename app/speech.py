"""Speech to text and text to speech with Sarvam. To change the provider, edit this file."""
import array
import asyncio
import base64
import io
import logging
import math
import os
import wave

import httpx2

from app import spending
from app.chat_rules import is_clear_yes, reply_language
from app.db import transaction
from app.errors import ServiceError
from app.timing import timed

API = "https://api.sarvam.ai"
HEAR_MODEL = "saaras:v4"
SPEAK_MODEL = "bulbul:v4-flash"
VOICE = "ritu_hi_customer_warm"  # a warm female Hindi voice. She speaks English and Hinglish too
TIMEOUT_SECONDS = 6  # then the browser takes over
TRANSPORT = None  # tests put a pretend Sarvam here
OPEN_SECONDS = 120  # how long an unused connection stays open. A new one takes 0.3 seconds
KEEP_SECONDS = 30  # how long a sound waits for the browser

MAX_SECONDS = 25  # for one recording. Sarvam allows 30
MAX_BYTES = 1_000_000  # about 30 seconds of sound
SECONDS_PER_DAY = 600  # of listening for each user, about Rs 5
LETTERS_PER_DAY = 10_000  # of speaking for each user, about Rs 20
QUIETEST = 60  # of 32768: speech with a quiet microphone is louder than this
ONE_ANSWER = 0.5  # rupees for one more sentence and Genie's answer
NOT_CLEAR = {"text": "", "clear": False}

log = logging.getLogger("cravegenie")
connection = {}  # the open connection to Sarvam, see http_client
started = {}  # (user id, text) -> the sound that we started before the browser asked for it


def read_sound(recording):
    """The samples of a WAV recording, and how many there are in a second."""
    try:
        with wave.open(io.BytesIO(recording)) as sound:
            if sound.getnchannels() != 1 or sound.getsampwidth() != 2:
                raise ValueError("not 16 bit mono")
            return array.array("h", sound.readframes(sound.getnframes())), sound.getframerate()
    except (wave.Error, EOFError, ValueError):
        raise ServiceError("bad_recording", "This is not a recording we can read.", 400) from None


def has_speech(samples, rate):
    """True if something is clearly louder than the background for a moment.

    This check is needed: for a silent recording a speech model can invent an order."""
    piece = rate // 50  # samples in 20 milliseconds
    loudness = sorted(math.sqrt(sum(s * s for s in samples[i:i + piece]) / piece)
                      for i in range(0, len(samples) - piece, piece))
    if not loudness:
        return False
    background = loudness[len(loudness) // 10]
    loud_pieces = [piece for piece in loudness if piece > max(QUIETEST, 3 * background)]
    return len(loud_pieces) >= 8  # 0.16 seconds. "हाँ" is longer, a click is shorter


def count_use(user, seconds=0, letters=0):
    """Count today's use in India. Refuse it if this user, or all users together, would go over the daily limit."""
    with transaction() as conn:
        counted = conn.execute(
            "INSERT INTO voice_usage AS used (user_id, day, seconds, letters) "
            "VALUES (%s, (now() AT TIME ZONE 'Asia/Kolkata')::date, %s, %s) "
            "ON CONFLICT (user_id, day) DO UPDATE "
            "SET seconds = used.seconds + excluded.seconds, letters = used.letters + excluded.letters "
            "WHERE used.seconds + excluded.seconds <= %s AND used.letters + excluded.letters <= %s RETURNING day",
            (user["id"], seconds, letters, SECONDS_PER_DAY, LETTERS_PER_DAY)).fetchone()
        if counted is None:
            raise ServiceError("voice_limit", "You have reached today's limit for voice. Please type your message.", 429)
        if not spending.reserve(conn, "voice", seconds * spending.HEARING_PRICE + letters * spending.SPEAKING_PRICE):
            # This error also undoes the count of the user above.
            raise ServiceError("voice_limit", "Our voice has reached its limit for today. Please type your message.", 429)


def is_ready(user):
    """True if our voice still works today for this user. The website asks before the first word, so no sentence gets lost."""
    if not os.environ.get("SARVAM_API_KEY"):
        return False
    with transaction() as conn:
        used = conn.execute("SELECT seconds, letters FROM voice_usage WHERE user_id = %s AND "
                            "day = (now() AT TIME ZONE 'Asia/Kolkata')::date", (user["id"],)).fetchone() or {"seconds": 0, "letters": 0}
    return used["seconds"] < SECONDS_PER_DAY and used["letters"] < LETTERS_PER_DAY and spending.has_money("voice", ONE_ANSWER)


def http_client():
    """One connection that stays open. A new one only for a new event loop, or for another pretend Sarvam in the tests."""
    belongs_to = (asyncio.get_running_loop(), TRANSPORT)
    if connection.get("belongs_to") != belongs_to:
        limits = httpx2.Limits(keepalive_expiry=OPEN_SECONDS)
        connection.update(belongs_to=belongs_to, http=httpx2.AsyncClient(timeout=TIMEOUT_SECONDS, transport=TRANSPORT, limits=limits))
    return connection["http"]


async def ask_sarvam(step, path, read_answer, **request):
    """Send one request. Any problem becomes "voice_busy", and the website then uses the browser's own voice."""
    key = os.environ.get("SARVAM_API_KEY", "")
    if key:
        try:
            with timed(step, "reading" if step == "hearing" else "voice"):
                response = await http_client().post(API + path, headers={"api-subscription-key": key}, **request)
            if response.status_code == 200:
                return read_answer(response.json())
            log.warning("Sarvam %s answered %s", path, response.status_code)
        except (httpx2.TransportError, ValueError, LookupError, TypeError) as error:
            log.warning("Sarvam %s failed: %s", path, type(error).__name__)
    raise ServiceError("voice_busy", "The voice is not available right now. Please type your message.", 503)


def checked(text, interrupted):
    """The answer for the website. While Genie was saying "yes or no", a yes could be her own voice, so we ask again."""
    if not text or (interrupted and is_clear_yes(text)):
        return NOT_CLEAR
    return {"text": text, "clear": True}


async def hear(user, recording, interrupted=False):
    """What the person said, as {"text", "clear"}. Unclear speech has no text, so it can never be a yes."""
    if len(recording) > MAX_BYTES:
        raise ServiceError("too_long", "This recording is too long.", 413)
    samples, rate = read_sound(recording)
    seconds = math.ceil(len(samples) / rate)
    if seconds > MAX_SECONDS:
        raise ServiceError("too_long", "This recording is too long.", 413)
    if not has_speech(samples, rate):
        return NOT_CLEAR
    await asyncio.to_thread(count_use, user, seconds=seconds)
    text = await ask_sarvam(
        "hearing", "/speech-to-text", lambda answer: answer["transcript"].strip(),
        files={"file": ("speech.wav", recording, "audio/wav")},
        # codemix: Hindi words in Devanagari, English words in English letters. unknown: find the language itself
        data={"model": HEAR_MODEL, "mode": "codemix", "language_code": "unknown"})
    return checked(text, interrupted)


def start_sound(user, text):
    """Start the sound of an answer that the browser will ask for in a moment. It is counted and limited like every other sound."""
    key = (user["id"], text)
    task = started[key] = asyncio.create_task(make_sound(user, text))
    task.add_done_callback(lambda done: done.cancelled() or done.exception())  # a problem is told to the browser that asks

    def forget():
        if started.get(key) is task:
            del started[key]
    asyncio.get_running_loop().call_later(KEEP_SECONDS, forget)


async def speak(user, text):
    """The text as an MP3 sound. If it was started already, the browser only collects it."""
    task = started.pop((user["id"], text), None)
    return await (task or make_sound(user, text))


async def make_sound(user, text):
    await asyncio.to_thread(count_use, user, letters=len(text))
    language = "en-IN" if reply_language([text]) == "English" else "hi-IN"  # decides how numbers are spoken
    return await ask_sarvam(
        "speaking", "/text-to-speech", lambda answer: base64.b64decode(answer["audios"][0]),
        json={"model": SPEAK_MODEL, "speaker": VOICE, "language_code": language, "text": text, "output_audio_codec": "mp3"})
