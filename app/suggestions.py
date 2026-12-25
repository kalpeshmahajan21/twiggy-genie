"""The user's usual dish. It is checked again every time, because the profile, the menu or the opening can change."""
from app.db import transaction
from app.safety import blocked_reasons

USUAL_AFTER = 2  # orders of the same dish


def find_usual(conn, user):
    """The dish this user ordered most, with every reason why it cannot be ordered now. None if there is no habit yet."""
    habit = conn.execute(
        "SELECT i.dish_id, count(*) AS times_ordered, (array_agg(i.quantity ORDER BY o.placed_at DESC))[1] AS quantity "
        "FROM order_items i JOIN orders o ON o.id = i.order_id WHERE o.user_id = %s AND o.cancelled_at IS NULL "
        "GROUP BY i.dish_id HAVING count(*) >= %s ORDER BY count(*) DESC, max(o.placed_at) DESC LIMIT 1",
        (user["id"], USUAL_AFTER)).fetchone()
    if habit is None:
        return None
    dish = conn.execute("SELECT * FROM dishes WHERE id = %s", (habit["dish_id"],)).fetchone()
    restaurant = conn.execute("SELECT * FROM restaurants WHERE id = %s", (dish["restaurant_id"],)).fetchone()

    reasons = blocked_reasons(user, dish)
    if not restaurant["is_open"]:
        reasons.append("the restaurant is closed now")
    if restaurant["city"] != user["city"]:
        reasons.append("the restaurant is in another city")
    if user["budget"] and dish["price"] * habit["quantity"] > user["budget"]:
        reasons.append("it costs more than the budget in the profile")
    return {**habit, "name": dish["name"], "restaurant": restaurant["name"], "price": dish["price"],
            "can_order": not reasons, "reasons": reasons}


def suggest(user):
    with transaction() as conn:
        return {"usual": find_usual(conn, user)}


def usual_fact(usual):
    """One line for the model. It has no dish or restaurant name, because names are not trusted text."""
    if usual is None:
        return "The user has no usual dish yet: no dish was ordered twice. If asked for the usual, say so and ask what they want"
    if not usual["can_order"]:
        return (f"The user's usual dish cannot be ordered now: {'; '.join(usual['reasons'])}. If asked for the usual, "
                "tell this reason and offer to find something else")
    return (f"The user's usual: dish_id {usual['dish_id']}, quantity {usual['quantity']}. We checked it now: safe and open. "
            "If the user asks for their usual, add exactly this dish without searching, then call preview_order")
