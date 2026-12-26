"""The cart. One per user, one restaurant at a time."""
from app.catalog import add_travel
from app.db import transaction
from app.errors import ServiceError
from app.safety import check_can_order

MAX_QUANTITY = 99


def read_cart(conn, user):
    """Build the cart with the full bill, always using current prices."""
    items = conn.execute(
        "SELECT d.id AS dish_id, d.name, d.rating, d.price AS unit_price, i.quantity, d.price * i.quantity AS line_total, "
        "d.prep_minutes, d.restaurant_id FROM cart_items i JOIN dishes d ON d.id = i.dish_id "
        "WHERE i.user_id = %s ORDER BY d.id", (user["id"],)).fetchall()

    restaurant, eta = None, None
    if items:
        row = conn.execute("SELECT * FROM restaurants WHERE id = %s", (items[0]["restaurant_id"],)).fetchone()
        restaurant = add_travel(user, row)
        # Dishes are cooked at the same time, so the slowest one decides.
        eta = max(item["prep_minutes"] for item in items) + restaurant["travel_minutes"]

    item_total = sum(item["line_total"] for item in items)
    # The dataset has no fees or tax. We show them as 0 instead of inventing a number.
    return {"restaurant": restaurant, "items": items, "item_total": item_total,
            "delivery_fee": 0, "tax": 0, "total": item_total, "eta_minutes": eta}


def lock_cart(conn, user):
    """Make other requests for this user's cart wait until this transaction ends."""
    return conn.execute("SELECT * FROM carts WHERE user_id = %s FOR UPDATE", (user["id"],)).fetchone()


def view_cart(user):
    with transaction() as conn:
        return read_cart(conn, user)


def clear_cart(user):
    with transaction() as conn:
        empty_cart(conn, user)


def remove_item(conn, user, dish_id):
    conn.execute("DELETE FROM cart_items WHERE user_id = %s AND dish_id = %s", (user["id"], dish_id))
    conn.execute("UPDATE carts SET restaurant_id = NULL WHERE user_id = %s "
                 "AND NOT EXISTS (SELECT 1 FROM cart_items WHERE user_id = %s)", (user["id"], user["id"]))


def empty_cart(conn, user):
    conn.execute("DELETE FROM cart_items WHERE user_id = %s", (user["id"],))
    conn.execute("UPDATE carts SET restaurant_id = NULL WHERE user_id = %s", (user["id"],))


def add_to_cart(user, request):
    """Add a dish, or set its exact quantity. With replace_cart the old cart is emptied first.

    Nothing is saved if any check fails."""
    if request.mode == "add" and request.quantity == 0:
        raise ServiceError("bad_quantity", "To remove a dish, use mode set with quantity 0", 422)

    with transaction() as conn:
        cart = lock_cart(conn, user)

        if request.replace_cart and request.quantity == 0:
            empty_cart(conn, user)
            return read_cart(conn, user)

        # Removing is always allowed, even if the dish is no longer safe for the user.
        if request.quantity == 0:
            remove_item(conn, user, request.dish_id)
            return read_cart(conn, user)

        dish = conn.execute("SELECT * FROM dishes WHERE id = %s", (request.dish_id,)).fetchone()
        if dish is None:
            raise ServiceError("not_found", f"No dish with id {request.dish_id}", 404)
        restaurant = conn.execute("SELECT * FROM restaurants WHERE id = %s", (dish["restaurant_id"],)).fetchone()
        check_can_order(user, dish, restaurant)

        if request.replace_cart:
            empty_cart(conn, user)
        elif cart["restaurant_id"] not in (None, restaurant["id"]):
            raise ServiceError("different_restaurant",
                               "Your cart has dishes from another restaurant. Send replace_cart to start again")

        current = conn.execute("SELECT quantity FROM cart_items WHERE user_id = %s AND dish_id = %s",
                               (user["id"], dish["id"])).fetchone()
        quantity = request.quantity
        if request.mode == "add" and current:
            quantity += current["quantity"]
        if quantity > MAX_QUANTITY:
            raise ServiceError("quantity_too_large", f"At most {MAX_QUANTITY} of one dish", 422)

        conn.execute("INSERT INTO cart_items (user_id, dish_id, quantity) VALUES (%s, %s, %s) "
                     "ON CONFLICT (user_id, dish_id) DO UPDATE SET quantity = EXCLUDED.quantity",
                     (user["id"], dish["id"], quantity))
        conn.execute("UPDATE carts SET restaurant_id = %s WHERE user_id = %s", (restaurant["id"], user["id"]))
        return read_cart(conn, user)
