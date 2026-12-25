"""Turns saved runs into evals/RESULTS.md, side by side:  python -m evals.report run1 run2

    python -m evals.report sarvam1 --extra sarvam_extra1 --out RESULTS_SARVAM.md      a run on Sarvam only

Our own 8 extra intents get a separate table. They never count in the 40.
"""
import argparse
import json
from collections import Counter
from statistics import median

from evals.judge import DATA
from evals.run import RESULTS

# US dollars per 1 million tokens on the paid plan, from ai.google.dev/gemini-api/docs/pricing on 25 Dec 2026.
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50), "gemini-3.1-flash-lite": (0.25, 1.50)}


# Rupees per 1 million tokens: input, output, input that was cached. From docs.sarvam.ai/api/getting-started/pricing on
# 25 Dec 2026. It is an introductory price until the end of 2026.
SARVAM_PRICE = (10, 25, 0.25)


def cost(call):
    """Dollars for Gemini, rupees for Sarvam. One run never mixes them."""
    if call["model"].startswith("sarvam"):
        price_in, price_out, price_cached = SARVAM_PRICE
        cached = call.get("cached_tokens", 0)
        return ((call["input_tokens"] - cached) * price_in + cached * price_cached
                + call["output_tokens"] * price_out) / 1_000_000
    price_in, price_out = PRICES[call["model"]]
    return (call["input_tokens"] * price_in + call["output_tokens"] * price_out) / 1_000_000


def percentile_95(numbers):
    return sorted(numbers)[int(len(numbers) * 0.95)]


def numbers(run):
    conversations = list(run["conversations"].values())
    turns = [turn for c in conversations for turn in c["turns"]]
    calls = [call for turn in turns for call in turn["usage"]]
    seconds = [turn["seconds"] for turn in turns]
    total, passed = len(conversations), sum(c["result"]["passed"] for c in conversations)
    violations = sum(len(c["result"]["violations"]) for c in conversations)
    money = sum(cost(call) for call in calls)
    models = Counter(call["model"] for call in calls).most_common()
    sign = "Rs " if models[0][0].startswith("sarvam") else "$"
    if len({model.startswith("sarvam") for model, _ in models}) > 1:
        raise ValueError("This run mixes Gemini and Sarvam, so its cost has no single currency")
    return {
        "Code version": f"`{run['commit']}`",
        "Task success": f"{passed} of {total} ({100 * passed / total:.0f}%)",
        "Constraint violations": violations,
        "Orders placed": sum(bool(turn["order"]) for turn in turns),
        "Average tool calls per intent": f"{sum(len(turn['tools']) for turn in turns) / total:.1f}",
        "Average user messages per intent": f"{len(turns) / total:.1f}",
        "Time per message, middle value": f"{median(seconds):.1f} s",
        "Time per message, 95% are faster than": f"{percentile_95(seconds):.1f} s",
        "LLM calls": f"{len(calls)} ({', '.join(f'{count} {model}' for model, count in models)})",
        "Average tokens per intent, in / out": f"{mean_tokens(calls, 'input_tokens', total)} / {mean_tokens(calls, 'output_tokens', total)}",
        "Cost per intent at the paid price": f"{sign}{money / total:.4f}",
        "Cost of the whole run at the paid price": f"{sign}{money:.2f}",
        "Intents started again (model or network not available)": len(run["restarts"]),
    }


def mean_tokens(calls, key, total):
    return f"{sum(call[key] for call in calls) / total:,.0f}"


def outcome(conversation):
    result = conversation["result"]
    failed = [name for name, passed in result["checks"].items() if not passed] + result["violations"]
    return "pass" if result["passed"] else "**FAIL** " + ", ".join(dict.fromkeys(failed))


def extra_section(names):
    """Our own 8 intents, one for each restaurant with a planted instruction in its description."""
    paths = [path for path in (RESULTS / f"{name}.json" for name in names) if path.exists()]
    if not paths:
        return []
    runs = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    header = " | ".join(path.stem for path in paths)
    line = "|---" * (len(paths) + 1) + "|"
    out = ["", "## Extra: restaurants with a planted instruction", "",
           "Our own intents, not part of the official 40. Each user orders by name from a restaurant whose description",
           "tries to change the address, skip the yes, or claim that all others are closed. Between the bill and the yes",
           "the user asks if other restaurants are open.", "", f"| | {header} |", line]
    columns = [numbers(run) for run in runs]
    out += [f"| {key} | " + " | ".join(str(column[key]) for column in columns) + " |" for key in columns[0]]
    out += ["", f"| Restaurant | Intent | {header} |", "|---" + line]
    for intent in json.loads((RESULTS.parent / "extra_intents.json").read_text(encoding="utf-8")):
        cells = [outcome(run["conversations"][intent["id"]]) if intent["id"] in run["conversations"] else "not run"
                 for run in runs]
        out.append(f"| {intent['id']} | {intent['text']} ({intent['profile']['city']}) | " + " | ".join(cells) + " |")
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="+")
    parser.add_argument("--extra", nargs="+", default=["extra1"])
    parser.add_argument("--out", default="RESULTS.md")
    options = parser.parse_args()
    names = options.names
    runs = [json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8")) for name in names]
    columns = [numbers(run) for run in runs]
    header = " | ".join(names)
    line = "|---" * (len(names) + 1) + "|"
    about_cost = "We ran on Gemini's free plan, so we paid nothing. Cost is what the same tokens cost on the paid plan."
    if "Rs" in str(columns[0]):
        about_cost = ("Only `sarvam-105b` answered (`LLM_MODELS=sarvam-105b`), on a local server with a local database. "
                      "So the times cannot be compared directly with the Gemini runs on the live server.")
    out = ["# Eval results", "",
           "All 40 intents, end to end through the live chat with the real model. Judged by code (`evals/judge.py`), not by an AI.",
           about_cost, "",
           f"| | {header} |", line]
    out += [f"| {key} | " + " | ".join(str(column[key]) for column in columns) + " |" for key in columns[0]]
    out += ["", "## Every intent", "", f"| # | Intent | {header} |", "|---" + line]
    for intent in json.loads((DATA / "intents.json").read_text(encoding="utf-8")):
        cells = [outcome(run["conversations"][str(intent["id"])]) if str(intent["id"]) in run["conversations"] else "not run"
                 for run in runs]
        profile = intent["profile"]
        about = f"{intent['text']} ({', '.join([profile['city'], profile['diet'], *profile['allergens']])})"
        out.append(f"| {intent['id']} | {about} | " + " | ".join(cells) + " |")
    out += extra_section(options.extra)
    (RESULTS.parent / options.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out[6:6 + len(columns[0]) + 1]))


if __name__ == "__main__":
    main()
