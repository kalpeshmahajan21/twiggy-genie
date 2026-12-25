"""Saves the conversation, counts the messages of the day, and knows if the user said yes to the bill."""
from psycopg.types.json import Jsonb

from app.chat_rules import asks_for_yes, is_clear_yes, is_question, payment_wish, reply_language, stated_budget
from app.db import transaction
from app.errors import ServiceError
from app.quantity import Wish

HISTORY_ROWS = 24  # how much of the conversation the model sees
MESSAGES_PER_DAY = 100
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


def recent_replies(user_id):
    """What we wrote in the last 12 hours, the newest first."""
    with transaction() as conn:
        rows = conn.execute("SELECT parts FROM chat_messages WHERE user_id = %s AND role = 'model' "
                            "AND created_at > now() - interval '12 hours' ORDER BY id DESC LIMIT 60", (user_id,)).fetchall()
    return [text for text in (message_text(row["parts"]) for row in rows) if text]


def clear_chat(user):
    with transaction() as conn:
        conn.execute("DELETE FROM chat_messages WHERE user_id = %s", (user["id"],))


def since_last_order(user_id, role):
    """The newest 20 texts of the user or of us since their last order, the newest first."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT parts FROM chat_messages WHERE user_id = %s AND role = %s AND created_at > "
            "COALESCE((SELECT max(placed_at) FROM orders WHERE user_id = %s), '-infinity') ORDER BY id DESC LIMIT 20",
            (user_id, role, user_id)).fetchall()
    return [message_text(row["parts"]) for row in rows]


def talk_since_last_order(user_id):
    """What the user and we wrote since their last order, as (role, text), the oldest first."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT role, parts FROM chat_messages WHERE user_id = %s AND role <> 'tool' AND created_at > "
            "COALESCE((SELECT max(placed_at) FROM orders WHERE user_id = %s), '-infinity') ORDER BY id DESC LIMIT 60",
            (user_id, user_id)).fetchall()
    return [(row["role"], text) for row in reversed(rows) if (text := message_text(row["parts"]))]


def offered_dish(user_id):
    """The {dish_id, quantity} that our code offered in its last message, or None. See offer_dish in agent.py."""
    rows = newest_rows(user_id, 3)
    if [row["role"] for row in rows] != ["tool", "model", "user"]:
        return None
    return rows[0]["parts"][0]["functionResponse"]["response"].get("offer")


def budget_from_chat(user_id):
    """The newest budget the user typed since their last order, or None."""
    budgets = [stated_budget(text) for text in since_last_order(user_id, "user")]
    return next((budget for budget in budgets if budget), None)


def payment_from_chat(user_id):
    """How the user wants to pay the next order: the newest thing they said about it. The wallet if they said nothing."""
    wishes = [payment_wish(text) for text in since_last_order(user_id, "user")]
    return "cash" if next((wish for wish in wishes if wish), None) == "cash" else "wallet"


def already_said(user_id, words):
    """True if we wrote these words since the last order."""
    return any(words in text for text in since_last_order(user_id, "model"))


def load_wish(user_id):
    """How many of which dish the user asked for since their last order, without what is already in the cart."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT role, parts FROM chat_messages WHERE user_id = %s AND role IN ('user', 'tool') AND created_at > "
            "COALESCE((SELECT max(placed_at) FROM orders WHERE user_id = %s), '-infinity') ORDER BY id DESC LIMIT 60",
            (user_id, user_id)).fetchall()
    wish = Wish()
    for row in reversed(rows):
        if row["role"] == "user":
            wish.hear(row["parts"][0]["text"])
        for part in row["parts"] if row["role"] == "tool" else []:
            dish = part["functionResponse"]["response"].get("changed")
            if dish:
                wish.added(dish)
    return wish


def language_of_chat(user_id):
    with transaction() as conn:
        rows = conn.execute("SELECT parts FROM chat_messages WHERE user_id = %s AND role = 'user' "
                            "ORDER BY id DESC LIMIT 5", (user_id,)).fetchall()
    return reply_language([row["parts"][0]["text"] for row in rows])


def why_not_place(user_id, confirmation_id):
    """Return why this order may not be placed yet, or None if the user has clearly said yes to exactly this bill."""
    with transaction() as conn:
        bill = newest_bill(conn, user_id)
        if bill is None:
            return "There is no bill yet. Call preview_order first"
        answers = conn.execute("SELECT id, parts FROM chat_messages WHERE user_id = %s AND role = 'user' "
                               "AND created_at > %s ORDER BY id", (user_id, bill["created_at"])).fetchall()
        if not answers:
            return "The user has not answered this bill yet. Stop here"
        first = answers[0]["id"]
        question = conn.execute("SELECT parts FROM chat_messages WHERE user_id = %s AND role = 'model' AND id < %s "
                                "ORDER BY id DESC LIMIT 1", (user_id, first)).fetchone()
        replies = conn.execute("SELECT count(*) AS count FROM chat_messages WHERE user_id = %s AND role <> 'user' "
                               "AND id > %s", (user_id, first)).fetchone()["count"]

    if confirmation_id != bill["id"]:
        return "That is not the newest confirmation id. " + NEW_BILL
    if replies:
        return "We already answered after this bill, so this yes may be about something else. " + NEW_BILL
    if question is None or not asks_for_yes(message_text(question["parts"]), bill["total"]):
        return "The user has not seen this bill in the chat. " + NEW_BILL
    # Usually there is one answer. There are more if we failed after the first yes and the user said yes again.
    if not all(is_clear_yes(message_text(answer["parts"])) for answer in answers):
        return ("The user's message is not a clear yes. If they asked for a change, make it and call preview_order. "
                "If they asked a question, answer it")
    return None


def newest_bill(conn, user_id):
    return conn.execute("SELECT id, total, created_at FROM confirmations WHERE user_id = %s "
                        "ORDER BY created_at DESC LIMIT 1", (user_id,)).fetchone()


def agreed_bill(user_id):
    """The id of the newest bill if the user has clearly said yes to it, or None."""
    with transaction() as conn:
        bill = newest_bill(conn, user_id)
    return bill["id"] if bill and why_not_place(user_id, bill["id"]) is None else None


def asked_beside_bill(user_id):
    """True if we just asked "Place this order?" and the user asked something back, such as "is it spicy?"."""
    with transaction() as conn:
        bill = newest_bill(conn, user_id)
    rows = newest_rows(user_id, 2)  # our last reply and the user's new message
    if bill is None or [row["role"] for row in rows] != ["model", "user"]:
        return False
    ours, theirs = [message_text(row["parts"]) for row in rows]
    return asks_for_yes(ours, bill["total"]) and is_question(theirs)


def count_message(user):
    """Count one chat message of today in India. Refuse it if the user already sent 100."""
    with transaction() as conn:
        counted = conn.execute(
            "INSERT INTO chat_usage (user_id, day, messages) VALUES (%s, (now() AT TIME ZONE 'Asia/Kolkata')::date, 1) "
            "ON CONFLICT (user_id, day) DO UPDATE SET messages = chat_usage.messages + 1 WHERE chat_usage.messages < %s "
            "RETURNING messages", (user["id"], MESSAGES_PER_DAY)).fetchone()
    if counted is None:
        raise ServiceError("daily_limit", f"You have sent {MESSAGES_PER_DAY} messages today, which is the limit. Your cart "
                                          "is safe. Please come back after midnight, India time", 429)
