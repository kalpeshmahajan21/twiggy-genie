"""Saves the conversation, and answers the two questions the chat rules ask about it."""
from psycopg.types.json import Jsonb

from app.chat_rules import is_clear_yes, reply_language, stated_budget
from app.db import transaction

HISTORY_ROWS = 24  # how much of the conversation the model sees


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
        text = "".join(part.get("text", "") for part in row["parts"])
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
    """Return why this order may not be placed yet, or None if the user has clearly said yes to it."""
    with transaction() as conn:
        bill = conn.execute("SELECT id, created_at FROM confirmations WHERE user_id = %s "
                            "ORDER BY created_at DESC LIMIT 1", (user_id,)).fetchone()
        message = conn.execute("SELECT parts, created_at FROM chat_messages WHERE user_id = %s AND role = 'user' "
                               "ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
    if bill is None:
        return "There is no bill yet. Call preview_order first"
    if confirmation_id != bill["id"]:
        return "That is not the newest confirmation id. Call preview_order and show the user the new bill"
    if message is None or message["created_at"] <= bill["created_at"]:
        return "The user has not answered this bill yet. Show it, ask for a clear yes, and stop here"
    if not is_clear_yes(message["parts"][0]["text"]):
        return ("The user's message is not a clear yes. If they asked for a change, make it and preview again. "
                "Otherwise ask them for a clear yes, and stop here")
    return None
