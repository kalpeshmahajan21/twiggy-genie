"""Pushes order status changes to the website by itself.

There is no background worker. The status depends only on the time since the order, so we know when the next change
comes. The open connection sleeps until then, reads the order again (it may be cancelled) and sends the news."""
import json
from asyncio import sleep
from datetime import timedelta

import anyio.to_thread

from app.chat_rules import status_text
from app.chat_store import language_of_chat
from app.orders import PREPARING_AT, delivery_map, next_change, open_orders

RIDER_SECONDS = 5  # how often the map moves while the food is on its way. This needs no database
KEEP_ALIVE_SECONDS = 20  # a silent connection may be cut, so we send an empty comment now and then
RIDERS = ("Ravi", "Sunita", "Imran", "Meena", "Arjun", "Lakshmi", "Joseph", "Farah")  # made-up names. The screen says "demo rider"


def rider_name(order_id):
    """The same order always gets the same name."""
    return RIDERS[int(order_id[-4:], 16) % len(RIDERS)]


def for_the_screen(order):
    """What the bill slip and the tracking page show. The times come from the same simulator as the status."""
    def at(minutes):
        return (order["placed_at"] + timedelta(minutes=minutes)).isoformat()
    keys = ("id", "status", "item_total", "delivery_fee", "tax", "total", "payment", "refunded", "eta_minutes")
    return {**{key: order[key] for key in keys}, "restaurant": order["restaurant_name"], "rider_name": rider_name(order["id"]),
            "items": [{key: item[key] for key in ("dish_id", "name", "quantity", "unit_price", "line_total", "rating")} for item in order["items"]],
            "steps": [{"name": name, "at": at(minutes)} for name, minutes in (
                ("Order placed", 0), ("Preparing", PREPARING_AT), ("Out for delivery", order["prep_minutes"]), ("Delivered", order["eta_minutes"]))]}


async def stream(user):
    in_thread = anyio.to_thread.run_sync
    known = {}  # order id -> the last status we sent
    while True:
        orders = await in_thread(open_orders, user, list(known))
        language = await in_thread(language_of_chat, user) if orders else None
        waits = []
        for order in orders:
            if known.get(order["id"]) != order["status"]:
                known[order["id"]] = order["status"]
                yield as_event({"type": "order", "id": order["id"], "status": order["status"],
                                "text": status_text(order, language), "map": order["map"], "order": for_the_screen(order)})
            if order["status"] in ("DELIVERED", "CANCELLED"):
                del known[order["id"]]
            else:
                waits.append(next_change(order["minutes"], order["prep_minutes"], order["eta_minutes"]))
        if not waits:
            yield as_event({"type": "done"})
            return

        left = min(waits) + 0.5  # half a second later, so the change has surely happened
        riding = [order for order in orders if order["status"] == "OUT_FOR_DELIVERY"]
        while left > 0:
            step = min(left, RIDER_SECONDS if riding else KEEP_ALIVE_SECONDS)
            await sleep(step)
            left -= step
            for order in riding:
                order["minutes"] += step / 60
                yield as_event({"type": "rider", "id": order["id"], "rider": delivery_map(order)["rider"]})
            if not riding:
                yield ": still here\n\n"


def as_event(event):
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
