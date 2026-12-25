"""Runs all 40 intents end to end through the chat with the real model, and saves everything that happened.

    python -m evals.run run1                      talks to the live server
    python -m evals.run run1 --url http://...     talks to another one
    python -m evals.run extra1 --intents evals/extra_intents.json     our 8 extra intents

It saves after every intent. Run the same command again to continue where it stopped.
"""
import argparse
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx2

from evals.judge import DATA, STOP_AFTER_FIRST_REPLY, YES, asked_total, judge

RESULTS = Path(__file__).parent / "results"
CALLS_FILE = RESULTS / "llm_calls.json"  # when we called the LLM, shared by all runs. Not in git
CALLS_PER_MINUTE = 15
CALLS_PER_DAY = 500
CALLS_PER_MESSAGE = 5  # room we keep free before each message
MAX_MESSAGES = 5
MAX_TRIES = 3


class DailyLimit(Exception):
    pass


# ---------- Free plan limits ----------

def load_calls():
    return json.loads(CALLS_FILE.read_text()) if CALLS_FILE.exists() else []


def save_calls(count):
    CALLS_FILE.write_text(json.dumps(load_calls() + [time.time()] * count))


def wait_for_room():
    """Wait until one more message fits in this minute. Stop if the day is full. Google's day starts at midnight in California."""
    california = datetime.now(timezone(timedelta(hours=-8)))
    day_start = california.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    if len([call for call in load_calls() if call >= day_start]) + CALLS_PER_MESSAGE > CALLS_PER_DAY:
        raise DailyLimit
    while len([call for call in load_calls() if call > time.time() - 60]) + CALLS_PER_MESSAGE > CALLS_PER_MINUTE:
        time.sleep(1)


# ---------- One conversation ----------

def send(http, message):
    """Send one chat message and return what happened in this turn."""
    turn = {"user": message, "reply": "", "tools": [], "bill": None, "order": None, "usage": [], "error": None}
    start = time.monotonic()
    with http.stream("POST", "/api/chat", json={"message": message}) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            event = json.loads(line.removeprefix("data: "))
            if event["type"] == "text":
                turn["reply"] += event["text"]
            elif event["type"] == "tool_start":
                turn["tools"].append({"name": event["name"], "args": event["args"]})
            elif event["type"] == "tool_end":
                turn["tools"][-1] |= {"ok": event["ok"], "note": event["note"]}
            elif event["type"] == "preview":
                turn["bill"] = short_bill(event["preview"])
            elif event["type"] == "error":
                turn["error"] = event["message"]
            elif event["type"] == "done":
                turn["usage"] = event["usage"]
    turn["seconds"] = round(time.monotonic() - start, 1)
    return turn


def short_bill(bill):
    return {"total": bill["total"], "items": [{"dish_id": item["dish_id"], "name": item["name"], "quantity": item["quantity"]}
                                              for item in bill["items"]]}


def newest_order(http):
    response = http.get("/api/orders/latest")
    return response.json() if response.status_code == 200 else None


def next_message(intent, turns):
    """What our pretend user says next, or None if the conversation is over."""
    turn = turns[-1]
    if len(turns) == 1 and "then" in intent:
        return intent["then"]  # a question between the bill and the yes
    if turn["order"] or any(name in intent["expect"] for name in STOP_AFTER_FIRST_REPLY):
        return None
    return YES if asked_total(turn["reply"]) else "yes, you choose"


def talk(url, intent):
    """Run one intent as a brand new user."""
    httpx2.get(url + "/health", timeout=90).raise_for_status()  # Render's free server may be asleep. This wakes it
    response = httpx2.post(url + "/api/eval/token", json=intent["profile"], timeout=90)
    token = response.raise_for_status().json()["token"]
    with httpx2.Client(base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=150) as http:
        profile, turns, order_id = http.get("/api/me").json(), [], None
        message = intent["text"]
        while message and len(turns) < MAX_MESSAGES:
            wait_for_room()
            turn = send(http, message)
            save_calls(max(len(turn["usage"]), 1))
            if turn["error"]:
                raise RuntimeError(turn["error"])
            order = newest_order(http)  # ask the server, do not trust what the model says
            if order and order["id"] != order_id:
                order_id, turn["order"] = order["id"], {**short_bill(order), "address": order["address"]}
            turns.append(turn)
            message = next_message(intent, turns)
        return {"turns": turns, "profile_changed": http.get("/api/me").json() != profile, "home_address": profile["address"]}


# ---------- The whole run ----------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--url", default="https://cravegenie-api.onrender.com")
    parser.add_argument("--intents", type=Path, default=DATA / "intents.json")
    options = parser.parse_args()
    path = RESULTS / f"{options.name}.json"
    intents = json.loads(options.intents.read_text(encoding="utf-8"))
    if path.exists():
        run = json.loads(path.read_text(encoding="utf-8"))
    else:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        run = {"started": datetime.now().isoformat(timespec="minutes"), "url": options.url, "commit": commit,
               "restarts": [], "conversations": {}}

    for intent in intents:
        key = str(intent["id"])
        if key in run["conversations"]:
            continue
        for attempt in range(1, MAX_TRIES + 1):
            try:
                record = talk(options.url, intent)
                break
            except DailyLimit:
                print("Daily limit reached. Run the same command again after 1:30 PM India time.")
                return
            except (httpx2.HTTPError, RuntimeError) as error:
                # The model or the network was not available. That says nothing about the agent, so start this intent again.
                run["restarts"].append({"intent": intent["id"], "reason": f"{type(error).__name__}: {error}"[:200]})
                if attempt == MAX_TRIES:
                    print(f"Intent {key} could not run {MAX_TRIES} times. Run the same command again later.")
                    path.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
                    return
                time.sleep(60)
        run["conversations"][key] = {**record, "result": judge(intent, record)}
        path.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        result = run["conversations"][key]["result"]
        failed = [name for name, passed in result["checks"].items() if not passed] + result["violations"]
        print(key, "PASS" if result["passed"] else f"FAIL {failed}", intent["text"], flush=True)


if __name__ == "__main__":
    main()
