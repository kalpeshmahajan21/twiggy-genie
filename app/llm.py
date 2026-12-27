"""Asks the LLM. It tries the models one after the other. gemini.py and sarvam.py know the format of each company."""
import asyncio
import json
import logging
import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx2

from app import gemini, sarvam, spending
from app.timing import timed

ALL_MODELS = "sarvam-105b,gemini-3.5-flash-lite,gemini-3.1-flash-lite"


def read_models(setting):
    """LLM_MODELS is a list with commas, the best model first. LLM_MODELS=sarvam-105b runs on Sarvam only."""
    return [name.strip() for name in (setting or ALL_MODELS).split(",")]


MODELS = read_models(os.environ.get("LLM_MODELS"))
SILENCE_SECONDS = 5  # a model that sends nothing for so long is left at once
SLOW_SECONDS = 120  # and then we ask it last for two minutes
RETRY_WAIT_SECONDS = 2
BUSY = {500, 502, 503, 504}
LIMIT_WAIT_SECONDS = 10  # if the answer does not say how long to wait
NOT_ALLOWED = {401, 402, 403}  # a wrong key or no credit. That will not change in the next seconds
NOT_ALLOWED_SECONDS = 600
TRANSPORT = None  # tests put a pretend provider here

# Sometimes the model writes a tool call as text. A normal reply never starts with one of these.
LEAKED_TOOL_CALL = ("<", "`", "{", "[", "call:", "print(", "default_api")

log = logging.getLogger("cravegenie")
now = time.time
resting = {}  # model that reached a limit -> the time when we may ask it again
slow = {}  # model that hung -> the time when we ask it normally again


class LLMError(Exception):
    """No model could answer. The message is safe to log: it never contains the key."""


class TryAgain(Exception):
    """The same model may work in a moment."""


class NextModel(Exception):
    """This model will not work now, so do not waste a second try on it."""


def provider(model):
    return sarvam if model.startswith("sarvam") else gemini


def usable_models():
    """Models with a key and below their limit. A slow one is skipped, unless there is no other."""
    ready = [model for model in MODELS if os.environ.get(provider(model).KEY) and now() >= resting.get(model, 0)]
    return [model for model in ready if now() >= slow.get(model, 0)] or ready


async def affordable_models():
    """The usable models, without Sarvam if today's money for it is used up. Gemini is free for us."""
    models = usable_models()
    if any(provider(model) is sarvam for model in models) and not await asyncio.to_thread(spending.has_money, "chat"):
        log.warning("The daily limit for Sarvam chat is reached")
        return [model for model in models if provider(model) is not sarvam]
    return models


async def stream(system, contents, tools, allow_tools=True):
    """Yield ("text", piece) while the model talks, then ("usage", tokens) and one ("parts", all_parts) at the end.

    The first model gets a second try after a short wait if it is busy. Then every other model gets one try.
    """
    reason = "every model has reached its limit"
    for number, model in enumerate(await affordable_models()):
        for wait in [0, RETRY_WAIT_SECONDS] if number == 0 else [0]:
            await asyncio.sleep(wait)
            started = False
            try:
                with timed(f"model {model}", "model"):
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
    may_cost = True  # also if we stop waiting: the model may have worked already
    try:
        async with httpx2.AsyncClient(timeout=None, transport=TRANSPORT) as http:  # we watch the time ourselves
            request = http.build_request("POST", url, json=body, headers=headers)
            response = await asyncio.wait_for(http.send(request, stream=True), SILENCE_SECONDS)
            may_cost = response.status_code == 200
            await check_status(model, response)
            lines = response.aiter_lines()
            while (line := await asyncio.wait_for(anext(lines, None), SILENCE_SECONDS)) is not None:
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
    except TimeoutError:
        slow[model] = now() + SLOW_SECONDS
        raise NextModel(f"sent nothing for {SILENCE_SECONDS} seconds") from None
    except httpx2.TransportError as error:
        may_cost = may_cost and not isinstance(error, httpx2.ConnectError)
        raise TryAgain(type(error).__name__) from None
    except ValueError:
        raise TryAgain("sent broken JSON") from None
    finally:
        if api is sarvam and may_cost:
            guess = {"input_tokens": len(json.dumps(body, ensure_ascii=False)) / 3, "output_tokens": 0}  # about 3 letters each
            await asyncio.to_thread(spending.add, "chat", spending.chat_cost(usage or guess))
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
        resting[model] = now() + NOT_ALLOWED_SECONDS
    raise NextModel(f"refused the request ({status})")  # a wrong key, no money left, no such model: another one may work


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
