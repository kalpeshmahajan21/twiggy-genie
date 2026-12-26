"""The demo wallet. It holds demo money only: there is no real payment and no card.

users.wallet_limit is None when the wallet is off. "Add demo money" fills the wallet up to this limit."""
from app.db import transaction
from app.errors import ServiceError

START_LIMIT = 2000  # rupees of demo money for each "Try the demo" user


def is_on(user):
    return user["wallet_limit"] is not None


def on_the_bill(user, payment, total):
    """What the bill says about paying, or None for a user without a wallet."""
    if payment is None:
        return None
    balance = user["wallet_balance"]
    enough = payment == "cash" or balance >= total
    after = balance if payment == "cash" else balance - total
    return {"payment": payment, "balance": balance, "balance_after": after if enough else None, "enough": enough,
            "limit": user["wallet_limit"]}


def check(user, total):
    """Refuse before anything is changed. user must be read inside the transaction that places the order."""
    if not is_on(user):
        raise ServiceError("no_wallet", "The demo wallet was turned off after this bill. Call preview_order again")
    if user["wallet_balance"] < total:
        raise ServiceError("low_balance", f"Nothing was ordered or paid. The demo wallet has Rs {user['wallet_balance']} and the order "
                                          f"costs Rs {total}. Call preview_order with payment cash, or let the user add demo money")


def pay(conn, user, total):
    """Take the money and return what is left. The WHERE makes it impossible to go below zero."""
    paid = conn.execute("UPDATE users SET wallet_balance = wallet_balance - %s WHERE id = %s AND wallet_balance >= %s "
                        "RETURNING wallet_balance", (total, user["id"], total)).fetchone()
    if paid is None:
        raise ServiceError("low_balance", "There is not enough demo money for this order. Nothing was ordered or paid")
    return paid["wallet_balance"]


def give_back(conn, order):
    """Return the money of a cancelled order. cancel_order holds the order, so this runs once per order. Returns the new balance."""
    return conn.execute("UPDATE users SET wallet_balance = wallet_balance + %s WHERE id = %s RETURNING wallet_balance",
                        (order["total"], order["user_id"])).fetchone()["wallet_balance"]


def turn_on(user):
    """The user chose the demo wallet while it was off. Users of /api/eval/token never get here."""
    with transaction() as conn:
        return conn.execute("UPDATE users SET wallet_limit = %s, wallet_balance = %s WHERE id = %s AND NOT is_eval RETURNING wallet_limit, wallet_balance",
                            (START_LIMIT, START_LIMIT, user["id"])).fetchone()


def fill(user):
    """Add demo money up to the limit. A higher balance, after a refund, stays."""
    with transaction() as conn:
        filled = conn.execute("UPDATE users SET wallet_balance = GREATEST(wallet_balance, wallet_limit) "
                              "WHERE id = %s AND wallet_limit IS NOT NULL RETURNING *", (user["id"],)).fetchone()
    if filled is None:
        raise ServiceError("no_wallet", "The demo wallet is off. It can be turned on in the profile")
    return filled


def in_profile(user):
    """The profile without a balance if the wallet is off."""
    return user if is_on(user) else {**user, "wallet_balance": None}
