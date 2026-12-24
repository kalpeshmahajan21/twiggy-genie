"""Saves the conversation, and answers the two questions the chat rules ask about it."""
from psycopg.types.json import Jsonb

from app.chat_rules import asks_for_yes, is_clear_yes, reply_language, stated_budget
from app.db import transaction

HISTORY_ROWS = 24  # how much of the conversation the model sees
NEW_BILL = "Call preview_order now to show a new bill, and stop"


def message_text(parts):
    return "".join(part.get("text", "") for part in parts)


def save(user_id, *messages):
    """Save (role, parts) pairs together, so a tool call is never stored without its answer."""
    with transaction() as conn:
        for role, parts in messages:
            conn.execute("INSERT INTO chat_messages (user_id, role, parts) VALUES (%s, %s, %s)",
                         (user_id, role, Jsonb(parts)))


def newest_rows(user_id, limit):
    with transaction() as conn:
        rows = conn.execute("SELECT role, parts FROM chat_messages WHERE user_id = %s ORDER BY id DESC LIMIT %s",
                            (user_id, limit)).fetchall()
    return rows[::-1]


def load_history(user_id):
    """The newest part of the conversation in the LLM's format. It must start with something the user said."""
    rows = newest_rows(user_id, HISTORY_ROWS)
    while rows and rows[0]["role"] != "user":
        rows.pop(0)
    return [{"role": "model" if row["role"] == "model" else "user", "parts": row["parts"]} for row in rows]


def read_chat(user):
    """The conversation as plain text, for the website."""
    messages = []
    for row in newest_rows(user["id"], 200):
        text = message_text(row["parts"])
        if text and row["role"] != "tool":
            messages.append({"role": "user" if row["role"] == "user" else "assistant", "text": text})
    return {"messages": messages}


def clear_chat(user):
    with transaction() as conn:
        conn.execute("DELETE FROM chat_messages WHERE user_id = %s", (user["id"],))


def budget_from_chat(user_id):
    """The newest budget the user typed since their last order, or None."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT parts FROM chat_messages WHERE user_id = %s AND role = 'user' AND created_at > "
            "COALESCE((SELECT max(placed_at) FROM orders WHERE user_id = %s), '-infinity') ORDER BY id DESC LIMIT 20",
            (user_id, user_id)).fetchall()
    budgets = [stated_budget(row["parts"][0]["text"]) for row in rows]
    return next((budget for budget in budgets if budget), None)


def language_of_chat(user_id):
    with transaction() as conn:
        rows = conn.execute("SELECT parts FROM chat_messages WHERE user_id = %s AND role = 'user' "
                            "ORDER BY id DESC LIMIT 5", (user_id,)).fetchall()
    return reply_language([row["parts"][0]["text"] for row in rows])


def why_not_place(user_id, confirmation_id):
    """Return why this order may not be placed yet, or None if the user has clearly said yes to exactly this bill."""
    with transaction() as conn:
        bill = conn.execute("SELECT id, total, created_at FROM confirmations WHERE user_id = %s "
                            "ORDER BY created_at DESC LIMIT 1", (user_id,)).fetchone()
        if bill is None:
            return "There is no bill yet. Call preview_order first"
        answers = conn.execute("SELECT id, parts FROM chat_messages WHERE user_id = %s AND role = 'user' "
                               "AND created_at > %s ORDER BY id", (user_id, bill["created_at"])).fetchall()
        if not answers:
            return "The user has not answered this bill yet. Stop here"
        reply = conn.execute("SELECT parts FROM chat_messages WHERE user_id = %s AND role = 'model' AND id < %s "
                             "ORDER BY id DESC LIMIT 1", (user_id, answers[0]["id"])).fetchone()

    if confirmation_id != bill["id"]:
        return "That is not the newest confirmation id. " + NEW_BILL
    if len(answers) > 1:
        return "The user said something else after the bill, so this yes may be about that. " + NEW_BILL
    if reply is None or not asks_for_yes(message_text(reply["parts"]), bill["total"]):
        return "The user has not seen this bill in the chat. " + NEW_BILL
    if not is_clear_yes(message_text(answers[0]["parts"])):
        return ("The user's message is not a clear yes. If they asked for a change, make it and call preview_order. "
                "If they asked a question, answer it")
    return None
