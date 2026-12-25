"""Google Gemini's format. Our chat history is already saved in it, so there is little to convert."""
import os

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
KEY = "GEMINI_API_KEY"

# Gemini signs its tool calls and refuses a message whose first call has no signature.
# This is Google's marker for a call that another model, or our own code, made.
NO_SIGNATURE = "skip_thought_signature_validator"


def request(model, system, contents, tools, allow_tools):
    """Returns (url, headers, body)."""
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{**message, "parts": mark_unsigned(message["parts"])} for message in contents],
        "tools": [{"functionDeclarations": tools}] if tools else [],
        "toolConfig": {"functionCallingConfig": {"mode": "AUTO" if allow_tools else "NONE"}},
    }
    return URL.format(model=model), {"x-goog-api-key": os.environ[KEY]}, body


def mark_unsigned(parts):
    """Put the marker on the first tool call if it has no signature. The saved history is not changed."""
    first = next((i for i, part in enumerate(parts) if "functionCall" in part), None)
    if first is None or "thoughtSignature" in parts[first]:
        return parts
    return [*parts[:first], {**parts[first], "thoughtSignature": NO_SIGNATURE}, *parts[first + 1:]]


def read_parts(chunk):
    candidates = chunk.get("candidates") or [{}]
    parts = candidates[0].get("content", {}).get("parts", [])
    return [part for part in parts if not part.get("thought")]  # skip the model's private thinking


def read_usage(chunk):
    usage = chunk.get("usageMetadata")
    if not usage:
        return None
    output = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)  # thinking is paid as output
    return {"input_tokens": usage.get("promptTokenCount", 0), "output_tokens": output}


def finish(parts):
    return parts
