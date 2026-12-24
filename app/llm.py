"""The only file that talks to the LLM. To change the model, set LLM_MODEL. To change the provider, edit this file."""
import asyncio
import json
import logging
import os

import httpx2

MODEL = os.environ.get("LLM_MODEL", "gemini-3.5-flash-lite")
BACKUP_MODEL = os.environ.get("LLM_BACKUP_MODEL", "gemini-3.1-flash-lite")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"

TIMEOUT_SECONDS = 30
RETRY_WAIT_SECONDS = 2
BUSY = {429, 500, 502, 503, 504}
TRANSPORT = None  # tests put a pretend Gemini here

# Sometimes the model writes a tool call as text. A normal reply never starts with one of these.
LEAKED_TOOL_CALL = ("<", "`", "{", "[", "call:", "print(", "default_api")


log = logging.getLogger("cravegenie")


class LLMError(Exception):
    """The LLM could not answer. The message is safe to log: it never contains the key."""


class TryAgain(Exception):
    """This attempt failed, but another one may work."""


async def stream(system, contents, tools, allow_tools=True):
    """Yield ("text", piece) while the model talks, then ("usage", tokens) and one ("parts", all_parts) at the end.

    If the model is busy: wait a moment, try once more, then use the backup model.
    """
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "tools": [{"functionDeclarations": tools}] if tools else [],
        "toolConfig": {"functionCallingConfig": {"mode": "AUTO" if allow_tools else "NONE"}},
    }
    reason = ""
    for model, wait in [(MODEL, 0), (MODEL, RETRY_WAIT_SECONDS), (BACKUP_MODEL, 0)]:
        await asyncio.sleep(wait)
        started = False
        try:
            async for event in ask_once(model, body):
                started = started or event[0] == "text"
                yield event
            return
        except TryAgain as error:
            reason = f"{model}: {error}"
            log.warning("LLM attempt failed. %s", reason)
            if started:
                break  # the user already saw half an answer, so do not start a second one
    raise LLMError(reason)


async def ask_once(model, body):
    """One request to one model."""
    parts, usage = [], {}
    headers = {"x-goog-api-key": os.environ.get("GEMINI_API_KEY", "")}
    try:
        async with httpx2.AsyncClient(timeout=TIMEOUT_SECONDS, transport=TRANSPORT) as http:
            async with http.stream("POST", URL.format(model=model), json=body, headers=headers) as response:
                if response.status_code in BUSY:
                    raise TryAgain(f"busy ({response.status_code})")
                if response.status_code != 200:
                    raise LLMError(f"{model} refused the request ({response.status_code})")
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    chunk = json.loads(line[6:])
                    usage = chunk.get("usageMetadata") or usage  # the last chunk has the final numbers
                    for part in read_parts(chunk):
                        parts.append(part)
                        if part.get("text"):
                            if len(parts) == 1 and part["text"].lstrip().startswith(LEAKED_TOOL_CALL):
                                raise TryAgain("wrote a tool call as text")
                            yield "text", part["text"]
    except httpx2.TransportError as error:
        raise TryAgain(type(error).__name__) from None
    if usage:
        output = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)  # thinking is paid as output
        yield "usage", {"model": model, "input_tokens": usage.get("promptTokenCount", 0), "output_tokens": output}
    if not any(part.get("text") or "functionCall" in part for part in parts):
        raise TryAgain("empty answer")
    yield "parts", parts


def read_parts(chunk):
    candidates = chunk.get("candidates") or [{}]
    parts = candidates[0].get("content", {}).get("parts", [])
    return [part for part in parts if not part.get("thought")]  # skip the model's private thinking
