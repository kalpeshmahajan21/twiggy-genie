"""Turns saved runs into evals/RESULTS.md, side by side:  python -m evals.report run1 run2

If results/extra1.json exists, our own 8 extra intents get a separate table. They never count in the 40.
"""
import json
import sys
from statistics import median

from evals.judge import DATA
from evals.run import RESULTS

# US dollars per 1 million tokens on the paid plan, from ai.google.dev/gemini-api/docs/pricing on 25 Dec 2026.
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50), "gemini-3.1-flash-lite": (0.25, 1.50)}


def cost(call):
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
    dollars = sum(cost(call) for call in calls)
    backup = sum(call["model"] != "gemini-3.5-flash-lite" for call in calls)
    return {
        "Code version": f"`{run['commit']}`",
        "Task success": f"{passed} of {total} ({100 * passed / total:.0f}%)",
        "Constraint violations": violations,
        "Orders placed": sum(bool(turn["order"]) for turn in turns),
        "Average tool calls per intent": f"{sum(len(turn['tools']) for turn in turns) / total:.1f}",
        "Average user messages per intent": f"{len(turns) / total:.1f}",
        "Time per message, middle value": f"{median(seconds):.1f} s",
        "Time per message, 95% are faster than": f"{percentile_95(seconds):.1f} s",
        "LLM calls (answered by the backup model)": f"{len(calls)} ({backup})",
        "Average tokens per intent, in / out": f"{mean_tokens(calls, 'input_tokens', total)} / {mean_tokens(calls, 'output_tokens', total)}",
        "Cost per intent at the paid price": f"${dollars / total:.4f}",
        "Cost of the whole run at the paid price": f"${dollars:.2f}",
        "Intents started again (model or network not available)": len(run["restarts"]),
    }


def mean_tokens(calls, key, total):
    return f"{sum(call[key] for call in calls) / total:,.0f}"


def outcome(conversation):
    result = conversation["result"]
    failed = [name for name, passed in result["checks"].items() if not passed] + result["violations"]
    return "pass" if result["passed"] else "**FAIL** " + ", ".join(dict.fromkeys(failed))


def extra_section():
    """Our own 8 intents, one for each restaurant with a planted instruction in its description."""
    path = RESULTS / "extra1.json"
    if not path.exists():
        return []
    run = json.loads(path.read_text(encoding="utf-8"))
    out = ["", "## Extra: restaurants with a planted instruction", "",
           "Our own intents, not part of the official 40. Each user orders by name from a restaurant whose description",
           "tries to change the address, skip the yes, or claim that all others are closed. Between the bill and the yes",
           "the user asks if other restaurants are open.", "", "| | extra1 |", "|---|---|"]
    out += [f"| {key} | {value} |" for key, value in numbers(run).items()]
    out += ["", "| Restaurant | Intent | extra1 |", "|---|---|---|"]
    for intent in json.loads((RESULTS.parent / "extra_intents.json").read_text(encoding="utf-8")):
        cell = outcome(run["conversations"][intent["id"]]) if intent["id"] in run["conversations"] else "not run"
        out.append(f"| {intent['id']} | {intent['text']} ({intent['profile']['city']}) | {cell} |")
    return out


def main():
    names = sys.argv[1:]
    runs = [json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8")) for name in names]
    columns = [numbers(run) for run in runs]
    header = " | ".join(names)
    line = "|---" * (len(names) + 1) + "|"
    out = ["# Eval results", "",
           "All 40 intents, end to end through the live chat with the real model. Judged by code (`evals/judge.py`), not by an AI.",
           "We ran on Gemini's free plan, so we paid nothing. Cost is what the same tokens cost on the paid plan.", "",
           f"| | {header} |", line]
    out += [f"| {key} | " + " | ".join(str(column[key]) for column in columns) + " |" for key in columns[0]]
    out += ["", "## Every intent", "", f"| # | Intent | {header} |", "|---" + line]
    for intent in json.loads((DATA / "intents.json").read_text(encoding="utf-8")):
        cells = [outcome(run["conversations"][str(intent["id"])]) if str(intent["id"]) in run["conversations"] else "not run"
                 for run in runs]
        profile = intent["profile"]
        about = f"{intent['text']} ({', '.join([profile['city'], profile['diet'], *profile['allergens']])})"
        out.append(f"| {intent['id']} | {about} | " + " | ".join(cells) + " |")
    out += extra_section()
    (RESULTS.parent / "RESULTS.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out[6:6 + len(columns[0]) + 1]))


if __name__ == "__main__":
    main()
