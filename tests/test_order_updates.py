"""Order updates pushed by the server. A pretend clock moves the orders back in time, so no test really waits."""
import asyncio
import json
from datetime import datetime

import pytest

from app import order_updates, users
from app.chat_rules import status_text
from app.db import transaction
from app.orders import next_change, rider_position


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
    assert [e["status"] for e in events if e["type"] == "order" and e["id"] == first["id"]] == ["PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert [e["status"] for e in events if e["type"] == "order" and e["id"] == second["id"]][0] == "PLACED"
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


# ---------- The map with the simulated rider ----------

def share_of_way(delivery_map):
    """0 at the restaurant, 1 at home."""
    start, home, rider = delivery_map["restaurant"], delivery_map["home"], delivery_map["rider"]
    return (rider["lat"] - start["lat"]) / (home["lat"] - start["lat"])


@pytest.mark.parametrize("minutes, share", [(0, 0), (14.9, 0), (15, 0), (20, 0.5), (24, 0.9), (25, 1), (99, 1)])
def test_the_rider_moves_by_the_server_clock(minutes, share):
    rider = rider_position({"lat": 10, "lng": 70}, {"lat": 20, "lng": 80}, minutes, prep_minutes=15, eta_minutes=25)
    assert rider == pytest.approx({"lat": 10 + 10 * share, "lng": 70 + 10 * share})


def test_the_order_has_a_map_from_the_restaurant_to_the_user(order):
    user, place = order
    placed = place()
    me = user.get("/api/me").json()
    with transaction() as conn:
        real = conn.execute("SELECT r.lat, r.lng FROM restaurants r JOIN orders o ON o.restaurant_id = r.id WHERE o.id = %s",
                            (placed["id"],)).fetchone()
    assert placed["map"] == {"simulated": True, "restaurant": real, "home": {"lat": me["lat"], "lng": me["lng"]}, "rider": real}
    assert user.cancel(placed["id"]).json()["map"] is None  # nobody is riding


def test_moving_to_another_city_does_not_move_an_old_order(order):
    user, place = order
    home = place()["map"]["home"]
    user.patch("/api/me", {"city": "Mumbai"})
    assert user.track("latest").json()["map"]["home"] == home


def test_the_rider_is_pushed_every_few_seconds_while_the_food_is_on_the_way(order, clock):
    user, place = order
    place()
    events = read_all(user)
    out = next(i for i, event in enumerate(events) if event.get("status") == "OUT_FOR_DELIVERY")
    riders = [event for event in events if event["type"] == "rider"]
    assert len(riders) > 10 and events.index(riders[0]) > out
    way = [share_of_way({**events[out]["map"], "rider": event["rider"]}) for event in riders]
    assert way == sorted(way) and 0 < way[0] < 0.2 and 0.8 < way[-1] <= 1
    assert events[-2]["status"] == "DELIVERED" and share_of_way(events[-2]["map"]) == 1


def test_the_screen_gets_the_whole_slip_and_the_four_times(order, clock):
    user, place = order
    placed = place()
    event = read_all(user)[0]
    shown = event["order"]
    assert shown["id"] == placed["id"] == event["id"] and shown["total"] == placed["total"] and shown["restaurant"] == placed["restaurant_name"]
    assert shown["items"][0]["rating"] > 0 and shown["eta_minutes"] > 0
    assert shown["items"][0]["unit_price"] * shown["items"][0]["quantity"] == shown["items"][0]["line_total"]
    times = [datetime.fromisoformat(step["at"]) for step in shown["steps"]]
    assert [step["name"] for step in shown["steps"]] == ["Order placed", "Preparing", "Out for delivery", "Delivered"] and times == sorted(times)
    assert (times[-1] - times[0]).total_seconds() == placed["eta_minutes"] * 60


def test_the_demo_rider_keeps_the_name():
    from app.order_updates import RIDERS, rider_name
    assert rider_name("ORD-00000000A003") == rider_name("ORD-00000000A003") in RIDERS
    assert len({rider_name(f"ORD-0000{number:04X}") for number in range(8)}) == 8
