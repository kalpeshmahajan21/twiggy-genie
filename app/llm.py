"""Asks the LLM. It tries the models one after the other. gemini.py and sarvam.py know the format of each company."""
import asyncio
import json
import logging
import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx2

from app import gemini, sarvam

ALL_MODELS = "gemini-3.5-flash-lite,gemini-3.1-flash-lite,sarvam-105b"


def read_models(setting):
    """LLM_MODELS is a list with commas, the best model first. LLM_MODELS=sarvam-105b runs on Sarvam only."""
    return [name.strip() for name in (setting or ALL_MODELS).split(",")]


MODELS = read_models(os.environ.get("LLM_MODELS"))
TIMEOUT_SECONDS = 30
RETRY_WAIT_SECONDS = 2
BUSY = {500, 502, 503, 504}
NOT_ALLOWED = {402, 403, 404}  # no money left, a wrong key, or no such model. Another model may still work
LIMIT_WAIT_SECONDS = 10  # if the answer does not say how long to wait
TRANSPORT = None  # tests put a pretend provider here

# Sometimes the model writes a tool call as text. A normal reply never starts with one of these.
LEAKED_TOOL_CALL = ("<", "`", "{", "[", "call:", "print(", "default_api")

log = logging.getLogger("cravegenie")
now = time.time
resting = {}  # model that reached a limit -> the time when we may ask it again


class LLMError(Exception):
    """No model could answer. The message is safe to log: it never contains the key."""


class TryAgain(Exception):
    """The same model may work in a moment."""


class NextModel(Exception):
    """This model will not work now, so do not waste a second try on it."""


def provider(model):
    return sarvam if model.startswith("sarvam") else gemini


def usable_models():
    return [model for model in MODELS if os.environ.get(provider(model).KEY) and now() >= resting.get(model, 0)]


async def stream(system, contents, tools, allow_tools=True):
    """Yield ("text", piece) while the model talks, then ("usage", tokens) and one ("parts", all_parts) at the end.

    The first model gets a second try after a short wait. Then every other model gets one try.
    """
    reason = "every model has reached its limit"
    for number, model in enumerate(usable_models()):
        for wait in [0, RETRY_WAIT_SECONDS] if number == 0 else [0]:
            await asyncio.sleep(wait)
            started = False
            try:
                async for event in ask_once(model, system, contents, tools, allow_tools):
                    started = started or event[0] == "text"
                    yield event
                return
            except (TryAgain, NextModel) as error:
                reason = f"{model}: {error}"
                log.warning("LLM attempt failed. %s", reason)
                if started:
                    raise LLMError(reason) from None  # the user already saw half an answer, so do not start a second one
                if isinstance(error, NextModel):
                    break
    raise LLMError(reason)


async def ask_once(model, system, contents, tools, allow_tools):
    """One request to one model."""
    api = provider(model)
    url, headers, body = api.request(model, system, contents, tools, allow_tools)
    parts, usage = [], None
    try:
        async with httpx2.AsyncClient(timeout=TIMEOUT_SECONDS, transport=TRANSPORT) as http:
            async with http.stream("POST", url, json=body, headers=headers) as response:
                await check_status(model, response)
                async for line in response.aiter_lines():
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    chunk = json.loads(line[6:])
                    usage = api.read_usage(chunk) or usage  # the last chunk has the final numbers
                    for part in api.read_parts(chunk):
                        if not parts and set(part) == {"text"}:
                            part = {"text": part["text"].lstrip()}  # no empty lines before the answer
                            if not part["text"]:
                                continue
                        parts.append(part)
                        if part.get("text"):
                            if len(parts) == 1 and part["text"].startswith(LEAKED_TOOL_CALL):
                                raise TryAgain("wrote a tool call as text")
                            yield "text", part["text"]
        parts = api.finish(parts)
    except httpx2.TransportError as error:
        raise TryAgain(type(error).__name__) from None
    except ValueError:
        raise TryAgain("sent broken JSON") from None
    if usage:
        yield "usage", {"model": model, **usage}
    if not any(part.get("text") or "functionCall" in part for part in parts):
        raise TryAgain("empty answer")
    yield "parts", parts


async def check_status(model, response):
    """Turn a bad status into the right next step. The answer's own text is never repeated, it could hold a secret."""
    status = response.status_code
    if status == 200:
        return
    if status in BUSY:
        raise TryAgain(f"busy ({status})")
    if status == 429:
        await response.aread()
        resting[model] = limit_ends(response)
        raise NextModel("limit reached (429)")
    if status in NOT_ALLOWED:
        raise NextModel(f"not allowed ({status})")
    raise LLMError(f"{model} refused the request ({status})")


def limit_ends(response):
    """When may we ask this model again? A daily limit ends at midnight in California, which is Google's day."""
    if "PerDay" in response.text:
        california = datetime.fromtimestamp(now(), ZoneInfo("America/Los_Angeles"))
        tomorrow = california.date() + timedelta(days=1)
        return datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=california.tzinfo).timestamp()
    return now() + wait_seconds(response)


def wait_seconds(response):
    """Sarvam says it in the Retry-After header, Gemini as "retryDelay": "34s"."""
    try:
        if "retry-after" in response.headers:
            return float(response.headers["retry-after"])
        details = response.json()["error"]["details"]
        return next(float(detail["retryDelay"].rstrip("s")) for detail in details if "retryDelay" in detail)
    except (ValueError, KeyError, TypeError, StopIteration):
        return LIMIT_WAIT_SECONDS
