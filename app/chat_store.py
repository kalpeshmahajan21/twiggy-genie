"""Saves the conversations, counts the messages of the day, and knows if the user said yes to the bill.

A user has several chats. open_chat() adds "chat_id" to the user, and everything here reads only that chat. So a budget, an offer
or a yes from one chat never counts in another one."""
import copy
from contextlib import contextmanager
from contextvars import ContextVar

from psycopg.types.json import Jsonb

from app.chat_rules import asks_for_yes, is_other_script, is_clear_yes, is_question, payment_wish, reply_language, stated_budget
from app.db import transaction
from app.errors import ServiceError
from app.hearing import HINDI_CALL, only_hello, with_one_name, without_name, words_of
from app.quantity import Wish

HISTORY_ROWS = 24  # how much of the conversation the model sees
MESSAGES_PER_DAY = 100
NEW_BILL = "Call preview_order now to show a new bill, and stop"


def message_text(parts):
    return "".join(part.get("text", "") for part in parts)


# ---------- The chats of a user ----------

def newest_chat(conn, user):
    return conn.execute("SELECT max(id) AS id FROM chats WHERE user_id = %s", (user["id"],)).fetchone()["id"]


def make_chat(conn, user):
    return conn.execute("INSERT INTO chats (user_id) VALUES (%s) RETURNING id", (user["id"],)).fetchone()["id"]


def open_chat(user, chat_id=None):
    """The user with a "chat_id": this chat if it is theirs, or the newest one if no id is given."""
    with transaction() as conn:
        if chat_id is None:
            chat_id = newest_chat(conn, user) or make_chat(conn, user)
        elif not conn.execute("SELECT 1 FROM chats WHERE id = %s AND user_id = %s", (chat_id, user["id"])).fetchone():
            raise ServiceError("not_found", "There is no such chat", 404)
    return {**user, "chat_id": chat_id}


def new_chat(user):
    """Start an empty chat. If the newest one is still empty, use that, so visits without a word leave nothing behind."""
    with transaction() as conn:
        newest = newest_chat(conn, user)
        if newest and not conn.execute("SELECT 1 FROM chat_messages WHERE chat_id = %s LIMIT 1", (newest,)).fetchone():
            return {"id": newest}
        return {"id": make_chat(conn, user)}


def list_chats(user):
    """The chats with at least one message of the user, the newest first."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT c.id, c.started_at, m.parts FROM chats c JOIN LATERAL (SELECT parts FROM chat_messages "
            "WHERE chat_id = c.id AND role = 'user' ORDER BY id LIMIT 1) m ON TRUE WHERE c.user_id = %s ORDER BY c.id DESC LIMIT 50",
            (user["id"],)).fetchall()
    return {"chats": [{"id": row["id"], "started_at": row["started_at"], "first_words": message_text(row["parts"])[:80]} for row in rows]}


def delete_chat(user, chat_id):
    """Delete one chat and its messages. Orders stay."""
    with transaction() as conn:
        if not conn.execute("DELETE FROM chats WHERE id = %s AND user_id = %s RETURNING id", (chat_id, user["id"])).fetchone():
            raise ServiceError("not_found", "There is no such chat", 404)


# ---------- The messages of one chat ----------

def save(user, *messages):
    """Save (role, parts) pairs together, so a tool call is never stored without its answer."""
    with transaction() as conn:
        for role, parts in messages:
            conn.execute("INSERT INTO chat_messages (user_id, chat_id, role, parts) VALUES (%s, %s, %s, %s)",
                         (user["id"], user["chat_id"], role, Jsonb(parts)))
    (remembered.get() or {}).clear()


remembered = ContextVar("newest rows of the chat", default=None)  # only while we answer one message
REMEMBER = 12


@contextmanager
def one_message():
    """Eight rules look at the newest rows of the chat. Inside this they are read once, and again after every save.

    The tools run in requests of their own, so the check before an order always reads the database."""
    before = remembered.set({})
    try:
        yield
    finally:
        remembered.reset(before)


def newest_rows(user, limit):
    known = remembered.get()
    if known is None or limit > REMEMBER:
        return read_rows(user, limit)
    if user["chat_id"] not in known:
        known[user["chat_id"]] = read_rows(user, REMEMBER)
    return copy.deepcopy(known[user["chat_id"]][-limit:])


def read_rows(user, limit):
    with transaction() as conn:
        rows = conn.execute("SELECT role, parts FROM chat_messages WHERE chat_id = %s ORDER BY id DESC LIMIT %s",
                            (user["chat_id"], limit)).fetchall()
    return rows[::-1]


def load_history(user):
    """The newest part of the conversation in the LLM's format. It must start with something the user said."""
    rows = newest_rows(user, HISTORY_ROWS)
    while rows and rows[0]["role"] != "user":
        rows.pop(0)
    return [{"role": "model" if row["role"] == "model" else "user", "parts": [without_notes(part) for part in row["parts"]]} for row in rows]


def without_notes(part):
    """A part as the model may see it. "screen", "choice" and "interrupted_at" are only for our own code."""
    return {key: value for key, value in part.items() if key not in ("screen", "choice", "interrupted_at")}


def on_screen(user):
    """The newest list of dishes on the screen, or []. See shortcuts.py."""
    lists = [part["screen"] for row in newest_rows(user, 12) for part in row["parts"] if part.get("screen")]
    return lists[-1] if lists else []


def open_choice(user):
    """The dishes of our last "Which one?", or None if the cart or the list changed after it. "just_asked": it was our last message."""
    rows = newest_rows(user, 12)[:-1]  # without the message that we answer now
    for age, row in enumerate(reversed(rows)):
        for part in row["parts"]:
            if part.get("choice"):
                return {**part["choice"], "just_asked": age == 0}
            if part.get("screen") or part.get("functionCall", {}).get("name") in ("add_to_cart", "preview_order", "place_order"):
                return None
    return None


def choice_replaces(user):
    """True if the open "Which one?" was about a correction: "No, actually Mysore masala dosa"."""
    choice = open_choice(user)
    return bool(choice and choice["replace"])


def read_chat(user):
    """The conversation as plain text, for the website."""
    messages = []
    for row in newest_rows(user, 200):
        text = message_text(row["parts"])
        if text and row["role"] != "tool":
            messages.append({"role": "user" if row["role"] == "user" else "assistant", "text": text})
    return {"messages": messages}


def cart_is_old(user):
    """True if this chat has not touched the cart yet, so what is in it comes from an earlier chat."""
    with transaction() as conn:
        return conn.execute("SELECT 1 FROM chat_messages WHERE chat_id = %s AND role = 'model' AND "
                            "(parts::text LIKE '%%add_to_cart%%' OR parts::text LIKE '%%preview_order%%') LIMIT 1", (user["chat_id"],)).fetchone() is None


def last_reply(user):
    """The last thing we wrote in this chat, or ""."""
    return next((text for row in reversed(newest_rows(user, 10)) if row["role"] == "model" and (text := message_text(row["parts"]))), "")


def recent_replies(user):
    """What we wrote in the last 12 hours, the newest first. This one reads all chats: after a no we stay quiet in a new chat too."""
    with transaction() as conn:
        rows = conn.execute("SELECT parts FROM chat_messages WHERE user_id = %s AND role = 'model' "
                            "AND created_at > now() - interval '12 hours' ORDER BY id DESC LIMIT 60", (user["id"],)).fetchall()
    return [text for text in (message_text(row["parts"]) for row in rows) if text]


def clear_chat(user):
    """Empty the newest chat."""
    with transaction() as conn:
        conn.execute("DELETE FROM chat_messages WHERE chat_id = %s", (newest_chat(conn, user),))


def since_last_order(user, role):
    """The newest 20 texts of the user or of us since their last order, the newest first."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT parts FROM chat_messages WHERE chat_id = %s AND role = %s AND created_at > "
            "COALESCE((SELECT max(placed_at) FROM orders WHERE user_id = %s), '-infinity') ORDER BY id DESC LIMIT 20",
            (user["chat_id"], role, user["id"])).fetchall()
    return [message_text(row["parts"]) for row in rows]


def talk_since_last_order(user):
    """What the user and we wrote since their last order, as (role, text), the oldest first."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT role, parts FROM chat_messages WHERE chat_id = %s AND role <> 'tool' AND created_at > "
            "COALESCE((SELECT max(placed_at) FROM orders WHERE user_id = %s), '-infinity') ORDER BY id DESC LIMIT 60",
            (user["chat_id"], user["id"])).fetchall()
    return [(row["role"], text) for row in reversed(rows) if (text := message_text(row["parts"]))]


def offered_dish(user):
    """The {dish_id, quantity} that our code offered in its last message, or None. See offer_dish in agent.py."""
    rows = newest_rows(user, 3)
    if [row["role"] for row in rows] != ["tool", "model", "user"]:
        return None
    return rows[0]["parts"][0]["functionResponse"]["response"].get("offer")


def refused_swap(user):
    """The dish that did not go into the cart because the cart has another restaurant, if we asked about it in our last message. Else None."""
    rows = newest_rows(user, 4)
    if [row["role"] for row in rows] != ["model", "tool", "model", "user"] or "?" not in message_text(rows[2]["parts"]):
        return None
    calls = [part["functionCall"] for part in rows[0]["parts"] if part.get("functionCall", {}).get("name") == "add_to_cart"]
    errors = [part["functionResponse"]["response"].get("error", "") for part in rows[1]["parts"]]
    if len(calls) != 1 or not any("from another restaurant" in error for error in errors):
        return None
    return {"dish_id": calls[0]["args"].get("dish_id"), "quantity": calls[0]["args"].get("quantity") or 1, "mode": "set", "replace_cart": True}


def budget_from_chat(user):
    """The newest budget the user typed since their last order, or None."""
    budgets = [stated_budget(text) for text in since_last_order(user, "user")]
    return next((budget for budget in budgets if budget), None)


def payment_from_chat(user):
    """How the user wants to pay the next order: the newest thing they said about it. The wallet if they said nothing."""
    wishes = [payment_wish(text) for text in since_last_order(user, "user")]
    return "cash" if next((wish for wish in wishes if wish), None) == "cash" else "wallet"


def load_wish(user):
    """How many of which dish the user asked for since their last order, without what is already in the cart."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT role, parts FROM chat_messages WHERE chat_id = %s AND role IN ('user', 'tool') AND created_at > "
            "COALESCE((SELECT max(placed_at) FROM orders WHERE user_id = %s), '-infinity') ORDER BY id DESC LIMIT 60",
            (user["chat_id"], user["id"])).fetchall()
    wish = Wish()
    for row in reversed(rows):
        if row["role"] == "user" and not is_other_script(row["parts"][0]["text"]):
            wish.hear(row["parts"][0]["text"])
        for part in row["parts"] if row["role"] == "tool" else []:
            dish = part["functionResponse"]["response"].get("changed")
            if dish:
                wish.added(dish)
    return wish


def language_of_chat(user):
    """From the last five messages. Order updates belong to no chat, so they follow the newest one."""
    with transaction() as conn:
        chat_id = user.get("chat_id") or newest_chat(conn, user)
        rows = conn.execute("SELECT parts FROM chat_messages WHERE chat_id = %s AND role = 'user' "
                            "ORDER BY id DESC LIMIT 5", (chat_id,)).fetchall()
    texts = [row["parts"][0]["text"] for row in rows]  # "Hey Genie" is the same in every language
    return reply_language([with_one_name(without_name(text)) for text in texts if not only_hello(text) or HINDI_CALL & words_of(text)])


def why_not_place(user, confirmation_id):
    """Return why this order may not be placed yet, or None if the user has clearly said yes to exactly this bill."""
    with transaction() as conn:
        bill = newest_bill(conn, user)
        if bill is None:
            return "There is no bill yet. Call preview_order first"
        answers = conn.execute("SELECT id, parts FROM chat_messages WHERE chat_id = %s AND role = 'user' "
                               "AND created_at > %s ORDER BY id", (user["chat_id"], bill["created_at"])).fetchall()
        if not answers:
            return "The user has not answered this bill yet. Stop here"
        first = answers[0]["id"]
        # The question must be newer than the bill. Else it was about an older bill, and this one was shown in another chat.
        question = conn.execute("SELECT parts FROM chat_messages WHERE chat_id = %s AND role = 'model' AND id < %s "
                                "AND created_at > %s ORDER BY id DESC LIMIT 1", (user["chat_id"], first, bill["created_at"])).fetchone()
        replies = conn.execute("SELECT count(*) AS count FROM chat_messages WHERE chat_id = %s AND role <> 'user' "
                               "AND id > %s", (user["chat_id"], first)).fetchone()["count"]

    if confirmation_id != bill["id"]:
        return "That is not the newest confirmation id. " + NEW_BILL
    if replies:
        return "We already answered after this bill, so this yes may be about something else. " + NEW_BILL
    if question is None or not asks_for_yes(message_text(question["parts"]), bill["total"]):
        return "The user has not seen this bill in the chat. " + NEW_BILL
    if any("interrupted_at" in answer["parts"][0] for answer in answers):
        return "The user talked over the question, so this yes does not count. " + NEW_BILL
    # Usually there is one answer. There are more if we failed after the first yes and the user said yes again.
    if not all(is_clear_yes(message_text(answer["parts"])) for answer in answers):
        return ("The user's message is not a clear yes. If they asked for a change, make it and call preview_order. "
                "If they asked a question, answer it")
    return None


def newest_bill(conn, user):
    return conn.execute("SELECT id, total, created_at FROM confirmations WHERE user_id = %s "
                        "ORDER BY created_at DESC LIMIT 1", (user["id"],)).fetchone()


def agreed_bill(user):
    """The id of the newest bill if the user has clearly said yes to it, or None."""
    with transaction() as conn:
        bill = newest_bill(conn, user)
    return bill["id"] if bill and why_not_place(user, bill["id"]) is None else None


def bill_was_asked(user):
    """True if our last message was "Shall I place the order?" for the newest bill."""
    with transaction() as conn:
        bill = newest_bill(conn, user)
    return bill is not None and asks_for_yes(last_reply(user), bill["total"])


def asked_beside_bill(user):
    """True if we just asked "Place this order?" and the user asked something back, such as "is it spicy?"."""
    with transaction() as conn:
        bill = newest_bill(conn, user)
    rows = newest_rows(user, 2)  # our last reply and the user's new message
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
