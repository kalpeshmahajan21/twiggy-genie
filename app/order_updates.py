"""Pushes order status changes to the website by itself.

There is no background worker. The status depends only on the time since the order, so we know when the next change
comes. The open connection sleeps until then, reads the order again (it may be cancelled) and sends the news."""
import json
from asyncio import sleep

import anyio.to_thread

from app.chat_rules import status_text
from app.chat_store import language_of_chat
from app.orders import delivery_map, next_change, open_orders

RIDER_SECONDS = 5  # how often the map moves while the food is on its way. This needs no database
KEEP_ALIVE_SECONDS = 20  # a silent connection may be cut, so we send an empty comment now and then


async def stream(user):
    in_thread = anyio.to_thread.run_sync
    known = {}  # order id -> the last status we sent
    while True:
        orders = await in_thread(open_orders, user, list(known))
        language = await in_thread(language_of_chat, user["id"]) if orders else None
        waits = []
        for order in orders:
            if known.get(order["id"]) != order["status"]:
                known[order["id"]] = order["status"]
                yield as_event({"type": "order", "id": order["id"], "status": order["status"],
                                "text": status_text(order, language), "map": order["map"]})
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
