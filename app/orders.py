"""Preview, place, track and cancel. Placing an order is only possible through place_order below."""
import hashlib
import json
import math
import secrets

from app import deals, wallet
from app.carts import lock_cart, read_cart
from app.db import transaction
from app.errors import ServiceError
from app.safety import check_can_order

ASK_AGAIN_ABOVE = 2000  # rupees
CONFIRMATION_MINUTES = 10

# Minutes after placing when these steps begin. Later steps depend on the dish and distance.
ACCEPTED_AT = 1
PREPARING_AT = 3


# ---------- Shared helpers ----------

def full_address(user):
    """ "Flat 12, Shivajinagar, 411005". The second line and the PIN code are optional."""
    return ", ".join(part for part in (user["address"], user["address_line2"], user["pincode"]) if part)


def cart_hash(user, cart):
    """A fingerprint of what the user agreed to: dishes, quantities, prices, total and address."""
    items = [[item["dish_id"], item["quantity"], item["unit_price"]] for item in cart["items"]]
    agreed = json.dumps([items, cart["total"], full_address(user), user["lat"], user["lng"]])
    return hashlib.sha256(agreed.encode()).hexdigest()


def check_cart(conn, user, cart):
    """Check every dish again. The profile, menu or opening may have changed since it was added."""
    dishes = conn.execute("SELECT * FROM dishes WHERE id = ANY(%s)",
                          ([item["dish_id"] for item in cart["items"]],)).fetchall()
    for dish in dishes:
        check_can_order(user, dish, cart["restaurant"])


def refuse_bills(user):
    """The user said no, so no bill that they have seen can place an order any more."""
    with transaction() as conn:
        conn.execute("UPDATE confirmations SET used_at = now() WHERE user_id = %s AND used_at IS NULL", (user["id"],))


def new_confirmation(conn, user, cart, is_second, payment):
    return conn.execute(
        "INSERT INTO confirmations (id, user_id, cart_hash, total, is_second, payment, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, now() + make_interval(mins => %s)) RETURNING *",
        ("conf_" + secrets.token_urlsafe(16), user["id"], cart_hash(user, cart), cart["total"],
         is_second, payment, CONFIRMATION_MINUTES)).fetchone()


# ---------- Preview ----------

def budget_warning(total, budget):
    if budget is None or total <= budget:
        return None
    return f"The total of Rs {total} is Rs {total - budget} over the budget of Rs {budget}"


def preview_order(user, request):
    """Show the full bill and hand out a confirmation id for exactly this cart."""
    budget = request.budget or user["budget"]
    payment = (request.payment or "wallet") if wallet.is_on(user) else None
    with transaction() as conn:
        lock_cart(conn, user)
        cart = read_cart(conn, user)
        if not cart["items"]:
            raise ServiceError("empty_cart", "The cart is empty. Add a dish with add_to_cart first")
        check_cart(conn, user, cart)
        confirmation = new_confirmation(conn, user, cart, is_second=False, payment=payment)
        deal = deals.compare(conn, user, cart, budget)
    return {**cart, "address": full_address(user), "budget": budget, "budget_warning": budget_warning(cart["total"], budget),
            "wallet": wallet.on_the_bill(user, payment, cart["total"]), "deal": deal,
            "confirmation_id": confirmation["id"], "expires_at": confirmation["expires_at"]}


# ---------- Place ----------

def check_confirmation(conn, user, confirmation_id):
    """Return the confirmation if it exists, belongs to this user, is unused and has not expired."""
    confirmation = conn.execute(
        "SELECT *, expires_at <= clock_timestamp() AS expired FROM confirmations WHERE id = %s AND user_id = %s",
        (confirmation_id, user["id"])).fetchone()
    if confirmation is None:
        raise ServiceError("unknown_confirmation",
                           "This confirmation id is not valid for this user. Call preview_order to get one")
    if confirmation["used_at"]:
        order = conn.execute("SELECT id FROM orders WHERE confirmation_id = %s", (confirmation_id,)).fetchone()
        if order:
            raise ServiceError("confirmation_used", f"This id already placed order {order['id']}. Do not order again")
        raise ServiceError("confirmation_used", "This confirmation id is no longer valid. Use the newest one, "
                                                "or call preview_order again")
    if confirmation["expired"]:
        raise ServiceError("confirmation_expired",
                           "This confirmation id has expired. Call preview_order and ask the user again")
    return confirmation


def save_order(conn, user, cart, confirmation):
    order_id = "ORD-" + secrets.token_hex(6).upper()
    travel = cart["restaurant"]["travel_minutes"]
    conn.execute(
        "INSERT INTO orders (id, user_id, restaurant_id, confirmation_id, address, item_total, delivery_fee, tax, "
        "total, prep_minutes, eta_minutes, lat, lng, payment) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (order_id, user["id"], cart["restaurant"]["id"], confirmation["id"], full_address(user), cart["item_total"],
         cart["delivery_fee"], cart["tax"], cart["total"], cart["eta_minutes"] - travel, cart["eta_minutes"],
         user["lat"], user["lng"], confirmation["payment"]))
    for item in cart["items"]:
        conn.execute("INSERT INTO order_items (order_id, dish_id, name, unit_price, quantity) "
                     "VALUES (%s, %s, %s, %s, %s)",
                     (order_id, item["dish_id"], item["name"], item["unit_price"], item["quantity"]))
    return order_id


def place_order(user, request):
    """Place the order, or refuse. Everything happens in one transaction: all of it or none of it."""
    with transaction() as conn:
        # The lock makes a second call for this user wait here until the first one has finished.
        lock_cart(conn, user)
        # Read the profile again and hold it, so diet, address or demo money cannot change halfway through.
        user = conn.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (user["id"],)).fetchone()

        confirmation = check_confirmation(conn, user, request.confirmation_id)
        cart = read_cart(conn, user)
        if cart_hash(user, cart) != confirmation["cart_hash"]:
            raise ServiceError("cart_changed", "The cart, a price or the address changed after the preview. "
                                               "Call preview_order and show the user the new bill")
        check_cart(conn, user, cart)
        payment = confirmation["payment"]
        if payment == "wallet":
            wallet.check(user, cart["total"])

        # From here on every open confirmation of this user is dead, so an old one cannot be reused.
        conn.execute("UPDATE confirmations SET used_at = now() WHERE user_id = %s AND used_at IS NULL", (user["id"],))

        if cart["total"] > ASK_AGAIN_ABOVE and not confirmation["is_second"]:
            second = new_confirmation(conn, user, cart, is_second=True, payment=payment)
            return {"status": "needs_second_confirmation", "confirmation_id": second["id"],
                    "wallet": wallet.on_the_bill(user, payment, cart["total"]),
                    "message": f"Not placed yet. The total of Rs {cart['total']} is above Rs {ASK_AGAIN_ABOVE}. "
                               "Ask the user to confirm once more, then call place_order with this new id"}

        order_id = save_order(conn, user, cart, confirmation)
        message, left = f"Order {order_id} is placed", None
        if payment == "wallet":
            left = wallet.pay(conn, user, cart["total"])  # the same transaction, so there is no order without the money
            message += f". Rs {cart['total']} paid from the demo wallet. Rs {left} of demo money left"
        conn.execute("DELETE FROM cart_items WHERE user_id = %s", (user["id"],))
        conn.execute("UPDATE carts SET restaurant_id = NULL WHERE user_id = %s", (user["id"],))
        return {"status": "placed", "message": message, "order": read_order(conn, user, order_id), "wallet_left": left}


# ---------- Track and cancel ----------

def order_status(minutes, prep_minutes, eta_minutes, cancelled):
    """The simulator: status depends only on the minutes since the order was placed."""
    if cancelled:
        return "CANCELLED"
    if minutes >= eta_minutes:
        return "DELIVERED"
    if minutes >= prep_minutes:
        return "OUT_FOR_DELIVERY"
    if minutes >= PREPARING_AT:
        return "PREPARING"
    if minutes >= ACCEPTED_AT:
        return "ACCEPTED"
    return "PLACED"


def next_change(minutes, prep_minutes, eta_minutes):
    """Seconds until the status changes again, or None if the order is finished."""
    if minutes >= eta_minutes:
        return None
    return min(60 * (step - minutes) for step in (ACCEPTED_AT, PREPARING_AT, prep_minutes, eta_minutes) if step > minutes)


def rider_position(restaurant, home, minutes, prep_minutes, eta_minutes):
    """Simulated: the rider leaves when the food is ready and moves in a straight line, only by our server's clock."""
    if minutes >= eta_minutes:
        return home
    share = max(0, minutes - prep_minutes) / (eta_minutes - prep_minutes) if eta_minutes > prep_minutes else 0
    return {axis: restaurant[axis] + share * (home[axis] - restaurant[axis]) for axis in ("lat", "lng")}


def delivery_map(order):
    restaurant = {"lat": order["from_lat"], "lng": order["from_lng"]}
    home = {"lat": order["to_lat"], "lng": order["to_lng"]}
    return {"simulated": True, "restaurant": restaurant, "home": home,
            "rider": rider_position(restaurant, home, order["minutes"], order["prep_minutes"], order["eta_minutes"])}


def open_orders(user, also=()):
    """Orders that are still on their way, plus the ones in `also`, oldest first."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT id FROM orders WHERE user_id = %s AND (id = ANY(%s) OR (cancelled_at IS NULL "
            "AND placed_at + make_interval(mins => eta_minutes) > clock_timestamp())) ORDER BY placed_at",
            (user["id"], list(also))).fetchall()
        return [read_order(conn, user, row["id"]) for row in rows]


def history(user, limit=30):
    """The orders of this user, the newest first. Also the finished and the cancelled ones."""
    with transaction() as conn:
        rows = conn.execute(
            "SELECT o.id, o.restaurant_id, r.name AS restaurant_name, o.placed_at, o.total, o.payment, o.prep_minutes, o.eta_minutes, o.cancelled_at, "
            "o.is_sample, EXTRACT(EPOCH FROM clock_timestamp() - o.placed_at)::float / 60 AS minutes, "
            "(SELECT json_agg(json_build_object('dish_id', i.dish_id, 'name', i.name, 'quantity', i.quantity) ORDER BY i.dish_id) "
            "FROM order_items i WHERE i.order_id = o.id) AS items "
            "FROM orders o JOIN restaurants r ON r.id = o.restaurant_id WHERE o.user_id = %s ORDER BY o.placed_at DESC LIMIT %s",
            (user["id"], limit)).fetchall()
    return [{**row, "status": order_status(row["minutes"], row["prep_minutes"], row["eta_minutes"], row["cancelled_at"])} for row in rows]


def read_order(conn, user, order_id):
    """Read one order of this user and lock it, so it cannot be cancelled twice at once."""
    order = conn.execute(
        "SELECT o.*, r.name AS restaurant_name, r.lat AS from_lat, r.lng AS from_lng, "
        "COALESCE(o.lat, u.lat) AS to_lat, COALESCE(o.lng, u.lng) AS to_lng, "
        "EXTRACT(EPOCH FROM clock_timestamp() - o.placed_at)::float / 60 AS minutes "
        "FROM orders o JOIN restaurants r ON r.id = o.restaurant_id JOIN users u ON u.id = o.user_id "
        "WHERE o.id = %s AND o.user_id = %s FOR UPDATE OF o", (order_id, user["id"])).fetchone()
    if order is None:
        raise ServiceError("not_found", f"You have no order with id {order_id}", 404)
    items = conn.execute("SELECT *, unit_price * quantity AS line_total, "
                         "(SELECT rating FROM dishes WHERE id = dish_id) AS rating FROM order_items "
                         "WHERE order_id = %s ORDER BY dish_id", (order_id,)).fetchall()
    status = order_status(order["minutes"], order["prep_minutes"], order["eta_minutes"], order["cancelled_at"])
    minutes_left = 0 if status == "CANCELLED" else max(0, math.ceil(order["eta_minutes"] - order["minutes"]))
    return {**order, "items": items, "status": status, "minutes_left": minutes_left,
            "refunded": order["total"] if status == "CANCELLED" and order["payment"] == "wallet" else 0,
            "map": None if status == "CANCELLED" else delivery_map(order)}


def track_order(user, order_id):
    """Read one order. The id "latest" means the newest one."""
    with transaction() as conn:
        if order_id == "latest":
            newest = conn.execute("SELECT id FROM orders WHERE user_id = %s ORDER BY placed_at DESC LIMIT 1",
                                  (user["id"],)).fetchone()
            if newest is None:
                raise ServiceError("not_found", "You have not placed any orders yet", 404)
            order_id = newest["id"]
        return read_order(conn, user, order_id)


def cancel_order(user, order_id):
    """Cancel, but only before the kitchen starts cooking."""
    with transaction() as conn:
        order = read_order(conn, user, order_id)
        if order["status"] == "CANCELLED":
            raise ServiceError("already_cancelled", f"Order {order_id} is already cancelled")
        if order["status"] not in ("PLACED", "ACCEPTED"):
            raise ServiceError("too_late_to_cancel", f"Order {order_id} is {order['status']}. "
                                                     "It can only be cancelled while PLACED or ACCEPTED")
        conn.execute("UPDATE orders SET cancelled_at = now() WHERE id = %s", (order_id,))
        left = wallet.give_back(conn, order) if order["payment"] == "wallet" else None
        return {**read_order(conn, user, order_id), "wallet_left": left}
