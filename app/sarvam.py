"""Sarvam's format. Our history is saved in Gemini's format, so everything is converted here, in both directions.

Docs: https://docs.sarvam.ai/api/token-factory/chat-completions.md
"""
import json
import os

URL = "https://api.sarvam.ai/v2/chat/completions"
KEY = "SARVAM_API_KEY"


# ---------- From our format to Sarvam's ----------

def request(model, system, contents, tools, allow_tools):
    """Returns (url, headers, body)."""
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, *to_messages(contents)],
        "tool_choice": "auto" if allow_tools else "none",
        "reasoning_effort": "low",  # this model always thinks. "low" is the fastest
        "max_tokens": 4096,  # its thinking counts too
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if tools:
        body["tools"] = [to_tool(tool) for tool in tools]
    return URL, {"api-subscription-key": os.environ[KEY]}, body


def to_tool(tool):
    return {"type": "function", "function": {"name": tool["name"], "description": tool["description"],
                                             "parameters": tool["parametersJsonSchema"]}}


def to_messages(contents):
    """Only text, tool calls and tool answers are copied. So Gemini's own fields, like its signatures, are left out."""
    messages = []
    for number, content in enumerate(contents):
        parts = content["parts"]
        text = "".join(part.get("text", "") for part in parts)
        calls = [part["functionCall"] for part in parts if "functionCall" in part]
        answers = [part["functionResponse"] for part in parts if "functionResponse" in part]
        if calls:
            messages.append({"role": "assistant", "content": text, "tool_calls": [
                {"id": f"call_{number}_{i}", "type": "function",
                 "function": {"name": call["name"], "arguments": json.dumps(call.get("args") or {}, ensure_ascii=False)}}
                for i, call in enumerate(calls)]})
        elif answers:  # they always follow their calls, in the same order
            messages += [{"role": "tool", "tool_call_id": f"call_{number - 1}_{i}",
                          "content": json.dumps(answer["response"], ensure_ascii=False)} for i, answer in enumerate(answers)]
        else:
            messages.append({"role": "assistant" if content["role"] == "model" else "user", "content": text})
    return messages


# ---------- From Sarvam's format to ours ----------

def read_parts(chunk):
    """Text is ready at once. A tool call comes in pieces, which finish() puts together. Thinking is skipped."""
    parts = []
    for choice in chunk.get("choices") or []:
        delta = choice.get("delta") or {}
        if delta.get("content"):
            parts.append({"text": delta["content"]})
        parts += [{"piece": piece} for piece in delta.get("tool_calls") or []]
    return parts


def read_usage(chunk):
    usage = chunk.get("usage")
    if not usage:
        return None
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)  # these are much cheaper
    return {"input_tokens": usage["prompt_tokens"], "output_tokens": usage["completion_tokens"], "cached_tokens": cached}


def finish(parts):
    """Join the pieces of each tool call. Raises ValueError if the arguments are not complete JSON."""
    calls = {}
    for part in parts:
        if "piece" not in part:
            continue
        piece = part["piece"]
        call = calls.setdefault(piece.get("index", 0), {"name": "", "args": "", "id": None})
        call["id"] = piece.get("id") or call["id"]
        function = piece.get("function") or {}
        call["name"] += function.get("name") or ""
        call["args"] += function.get("arguments") or ""
    texts = [part for part in parts if "text" in part]
    return texts + [{"functionCall": {**call, "args": json.loads(call["args"] or "{}")}} for call in calls.values()]
