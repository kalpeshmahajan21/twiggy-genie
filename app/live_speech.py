"""Live speech to text: the browser sends sound to us, we send it to Sarvam, and the words come back while the person speaks.

The key stays here. The first message holds the login token, so it is never in an address or a log."""
import asyncio
import json
import logging
import math
import os
from urllib.parse import urlencode

from fastapi import WebSocketDisconnect
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from app import quantity, speech, users
from app.complete import is_complete
from app.errors import ServiceError
from app.timing import current, timed

RATE = 16_000
SECOND = 2 * RATE  # bytes: every sample has 2
WAIT = 5  # seconds, for the login and for the final text
QUIET = 10  # seconds without sound from the browser, then something is wrong
URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws?" + urlencode({
    "model": speech.HEAR_MODEL, "mode": "codemix", "language_code": "auto", "sample_rate": RATE, "encoding": "linear16",
    "stream_type": "fast", "endpointing": "manual"})  # manual: the browser decides when the person has finished
BUSY = ServiceError("voice_busy", "The voice is not available right now. Please type your message.", 503)

log = logging.getLogger("cravegenie")


def understood(text):
    """ "दो मसाला डोसा" becomes "2 Masala Dosa". Empty if our code is not sure about a dish or its number."""
    lines = []
    for item in quantity.read(text):
        if not isinstance(item.quantity, int) or not item.food:
            return ""
        lines.append(f"{item.quantity} " + quantity.in_order(item.food, text).title())
    return ", ".join(lines)


async def talk(socket):
    """One recording. Answers {"type": "partial", "text", "complete"} while the person speaks, and one "heard" or "error" at the end."""
    await socket.accept()
    try:
        hello = await asyncio.wait_for(socket.receive_json(), WAIT)
        token = hello.get("token") if isinstance(hello, dict) else None
        user = await asyncio.to_thread(users.user_from_token, token) if isinstance(token, str) else None
        if user is None:
            raise ServiceError("not_logged_in", "Your token is missing, wrong or expired. Log in again", 401)
        sound, text = await listen(socket, user)
        answer = speech.NOT_CLEAR
        if speech.has_speech(sound, RATE):
            answer = speech.checked(text, bool(hello.get("interrupted")))
        await socket.send_json({"type": "heard", **answer, "understood": understood(answer["text"]), "timing": current.get().milliseconds()})
        await socket.close()
    except WebSocketDisconnect:
        pass  # the person left. Nothing was sent to the chat
    except (ServiceError, OSError, TimeoutError, ValueError, WebSocketException) as error:
        problem = error if isinstance(error, ServiceError) else BUSY
        log.warning("Live hearing failed: %s", problem.code if problem is error else type(error).__name__)
        await socket.send_json({"type": "error", "message": problem.message})
        await socket.close()


async def listen(socket, user):
    """Pass the sound on until the browser says that it is over. Returns the sound and the final text."""
    key = os.environ.get("SARVAM_API_KEY", "")
    if not key:
        raise BUSY
    async with connect(URL, additional_headers={"Api-Subscription-Key": key}, open_timeout=WAIT) as sarvam:
        await sarvam.send(json.dumps({"event": "speech_start"}))
        answers = asyncio.create_task(read_answers(sarvam, socket))
        try:
            sound = await pass_on(socket, sarvam, user)
            await sarvam.send(json.dumps({"event": "speech_end"}))
            await sarvam.send(json.dumps({"event": "end"}))
            with timed("hearing, live", "reading"):
                return sound, await asyncio.wait_for(answers, WAIT)
        finally:
            answers.cancel()


async def pass_on(socket, sarvam, user):
    """Every second is counted before Sarvam gets it."""
    sound, counted = b"", 0
    while True:
        message = await asyncio.wait_for(socket.receive(), QUIET)
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect
        piece = message.get("bytes")
        if not piece or len(sound) + len(piece) > speech.MAX_SECONDS * SECOND:
            return memoryview(sound[:len(sound) // 2 * 2]).cast("h")
        sound += piece
        new_seconds = math.ceil(len(sound) / SECOND) - counted
        if new_seconds:
            await asyncio.to_thread(speech.count_use, user, seconds=new_seconds)
            counted += new_seconds
        await sarvam.send(piece)


async def read_answers(sarvam, socket):
    """Show the words that are not final yet, and return the final text."""
    final = []
    async for message in sarvam:
        answer = json.loads(message)
        if answer["event"] == "transcript.partial":
            await socket.send_json({"type": "partial", "text": answer["text"], "complete": is_complete(answer["text"])})
        elif answer["event"] == "transcript.final":
            final.append(answer["text"].strip())
        elif answer["event"] == "session.end":
            break
        elif answer["event"] == "error" and answer.get("is_fatal"):
            log.warning("Sarvam live error: %s", answer.get("code"))
            raise BUSY
    return " ".join(final).strip()
