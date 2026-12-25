"""Order updates pushed by the server. A pretend clock moves the orders back in time, so no test really waits."""
import asyncio
import json

import pytest

from app import order_updates, users
from app.chat_rules import status_text
from app.db import transaction
from app.orders import next_change


def run_sql(sql, *values):
    with transaction() as conn:
        conn.execute(sql, values)


def account(user):
    return users.user_from_token(user.headers["Authorization"].split(" ")[1])


@pytest.fixture
def order(make_user, find_dish):
    """Returns (user, place). place() orders one dish and returns the order."""
    user = make_user()
    dish = find_dish("cardinality(d.allergens) = 0")

    def place():
        user.add(dish["id"])
        return user.place(user.preview().json()["confirmation_id"]).json()["order"]
    return user, place


@pytest.fixture
def clock(order, monkeypatch):
    """Every wait moves the user's orders back by that time. Returns the list of waits in seconds."""
    waits = []
    me = account(order[0])

    async def sleep(seconds):
        waits.append(seconds)
        assert len(waits) < 1000, "it never ends"
        run_sql("UPDATE orders SET placed_at = placed_at - make_interval(secs => %s) WHERE user_id = %s", seconds, me["id"])
    monkeypatch.setattr(order_updates, "sleep", sleep)
    return waits


def read_all(user, on_event=lambda event: None):
    """Read the stream until the server ends it. Returns the events."""
    async def go():
        events = []
        async for line in order_updates.stream(account(user)):
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
                on_event(events[-1])
        return events
    return asyncio.run(go())


def statuses(events):
    return [event["status"] for event in events if event["type"] == "order"]


@pytest.mark.parametrize("minutes, seconds", [(0, 60), (0.5, 30), (1, 120), (3, 720), (14, 60), (15, 600), (25, None), (99, None)])
def test_next_change(minutes, seconds):
    assert next_change(minutes, prep_minutes=15, eta_minutes=25) == seconds


def test_every_status_is_pushed_once_and_then_the_stream_ends(order, clock):
    user, place = order
    placed = place()
    events = read_all(user)
    assert statuses(events) == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert events[-1] == {"type": "done"}
    assert all(event["id"] == placed["id"] for event in events[:-1])
    assert max(clock) <= order_updates.KEEP_ALIVE_SECONDS


def test_the_database_is_read_only_when_something_changes(order, clock, monkeypatch):
    # Waiting must not keep the database awake.
    user, place = order
    place()
    reads = []
    real = order_updates.open_orders
    monkeypatch.setattr(order_updates, "open_orders", lambda *args: reads.append(1) or real(*args))
    read_all(user)
    assert len(reads) <= 6
    assert len(clock) > 20


def test_a_cancelled_order_ends_the_stream(order, clock):
    user, place = order
    placed = place()

    def cancel(event):
        if event.get("status") == "ACCEPTED":
            assert user.cancel(placed["id"]).status_code == 200
    assert statuses(read_all(user, cancel)) == ["PLACED", "ACCEPTED", "CANCELLED"]


def test_two_orders_at_the_same_time(order, clock):
    user, place = order
    first = place()
    run_sql("UPDATE orders SET placed_at = placed_at - interval '5 minutes' WHERE id = %s", first["id"])
    second = place()
    events = read_all(user)
    assert [e["status"] for e in events if e.get("id") == first["id"]] == ["PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert [e["status"] for e in events if e.get("id") == second["id"]][0] == "PLACED"
    assert statuses(events).count("DELIVERED") == 2


def test_without_an_open_order_the_stream_ends_at_once(order, clock, make_user):
    user, place = order
    place()
    assert read_all(make_user()) == [{"type": "done"}]  # and never shows the order of someone else
    assert clock == []


def test_the_endpoint(order, client):
    user, place = order
    done = place()
    run_sql("UPDATE orders SET placed_at = placed_at - interval '3 hours' WHERE id = %s", done["id"])
    answer = user.get("/api/orders/updates")
    assert answer.headers["content-type"].startswith("text/event-stream")
    assert answer.text == 'data: {"type": "done"}\n\n'
    assert client.get("/api/orders/updates").status_code == 401


def test_the_text_uses_the_language_of_the_chat():
    order = {"restaurant_name": "Tiffin Cafe 71", "status": "PREPARING", "minutes_left": 30}
    assert status_text(order, "English") == "Tiffin Cafe 71 is preparing your food. About 30 minutes left."
    assert "30" in status_text(order, "Hinglish")
    assert "तैयार" in status_text(order, "Hindi in Devanagari script")
    for status in ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"):
        for language in ("English", "Hinglish", "Hindi in Devanagari script"):
            assert status_text({**order, "status": status}, language)
