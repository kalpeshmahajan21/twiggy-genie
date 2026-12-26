"""What we pay Sarvam: one daily limit in rupees for all users together, one for voice and one for the chat.

The limits of one user are not enough, because "Try the demo" makes a new user on every click.
Prices are from docs.sarvam.ai/api/getting-started/pricing on 25 Dec 2026. The chat price is an offer until the end of 2026."""
import os

from app.db import transaction

SETTINGS = {"voice": ("VOICE_RUPEES_PER_DAY", 5), "chat": ("SARVAM_CHAT_RUPEES_PER_DAY", 3)}
HEARING_PRICE = 0.49 / 60  # for a second
SPEAKING_PRICE = 2 / 1000  # for a letter
CHAT_PRICE = (10, 25, 0.25)  # for 1 million tokens: input, output, input that was cached
TODAY = "(now() AT TIME ZONE 'Asia/Kolkata')::date"


def limit(what):
    name, default = SETTINGS[what]
    return float(os.environ.get(name) or default)


def chat_cost(usage):
    price_in, price_out, price_cached = CHAT_PRICE
    cached = usage.get("cached_tokens", 0)
    return ((usage["input_tokens"] - cached) * price_in + cached * price_cached + usage["output_tokens"] * price_out) / 1_000_000


def reserve(conn, what, rupees):
    """For voice, where we know the price before the call. Count it, or return False if it goes over today's limit."""
    return conn.execute(
        f"INSERT INTO spending (day, what, rupees) SELECT {TODAY}, %(what)s, %(rupees)s WHERE %(rupees)s <= %(limit)s "
        "ON CONFLICT (day, what) DO UPDATE SET rupees = spending.rupees + excluded.rupees "
        "WHERE spending.rupees + excluded.rupees <= %(limit)s RETURNING day",
        {"what": what, "rupees": rupees, "limit": limit(what)}).fetchone() is not None


def has_money(what, needed=0):
    """For the chat, where we know the price only after the call. So the last call can go a little over the limit.

    needed: how many rupees must still be left."""
    with transaction() as conn:
        spent = conn.execute(f"SELECT rupees FROM spending WHERE day = {TODAY} AND what = %s", (what,)).fetchone()
    return (float(spent["rupees"]) if spent else 0) + needed < limit(what)


def add(what, rupees):
    with transaction() as conn:
        conn.execute(f"INSERT INTO spending (day, what, rupees) VALUES ({TODAY}, %s, %s) "
                     "ON CONFLICT (day, what) DO UPDATE SET rupees = spending.rupees + excluded.rupees", (what, rupees))
