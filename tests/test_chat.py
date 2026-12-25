"""The chat agent on a real server, with a fake LLM that follows a script."""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import httpx2
import pytest

from app import agent, llm
from app.db import transaction
from tests.conftest import error_code
from tests.test_orders import count_orders

DISH = "D0001"  # Mysore Masala Dosa, Rs 343


def call(name, **args):
    return {"functionCall": {"name": name, "args": args, "id": name}}


def last_result(contents, name):
    """What the newest call of this tool answered."""
    return [p["functionResponse"]["response"] for c in contents for p in c["parts"]
            if p.get("functionResponse", {}).get("name") == name][-1]


def place_newest(contents):
    """What a careless model does: place the order with whatever id it saw last."""
    ids = [r["confirmation_id"] for c in contents for p in c["parts"] if "functionResponse" in p
           for r in [p["functionResponse"]["response"]] if r.get("confirmation_id")]
    return [call("place_order", confirmation_id=ids[-1])]


@pytest.fixture
def script(monkeypatch):
    """Each step is a list of parts, a text, or a function of the conversation so far."""
    def setup(*steps):
        steps, seen = list(steps), []

        async def fake_stream(system, contents, tools, allow_tools=True):
            seen.append({"system": system, "contents": json.loads(json.dumps(contents)), "tools": tools,
                         "allow_tools": allow_tools})
            step = steps.pop(0) if steps else "Done"
            step = step(contents) if callable(step) else step
            parts = [{"text": step}] if isinstance(step, str) else step
            for part in parts:
                if "text" in part:
                    yield "text", part["text"]
            yield "parts", parts
        monkeypatch.setattr(llm, "stream", fake_stream)
        return seen
    return setup


@pytest.fixture
def chat(server, make_user):
    """Returns (user, say). say(message) sends a chat message and returns the list of events."""
    def make(**profile):
        user = make_user(**profile)

        def say(message):
            response = httpx2.post(server + "/api/chat", json={"message": message}, headers=user.headers, timeout=90)
            assert response.status_code == 200, response.text
            assert response.headers["content-type"].startswith("text/event-stream")
            return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        return user, say
    return make


def of_type(events, kind):
    return [e for e in events if e["type"] == kind]


def tool_ends(events):
    return [(e["name"], e["ok"]) for e in of_type(events, "tool_end")]


# ---------- The basics ----------

def test_streams_text_tools_and_cart(chat, script):
    seen = script([call("add_to_cart", dish_id=DISH)], "Added!")
    user, say = chat()
    events = say("add a mysore masala dosa")
    assert [e["type"] for e in events] == ["tool_start", "tool_end", "cart", "text", "done"]
    assert of_type(events, "cart")[0]["cart"] == user.cart()
    assert {t["name"] for t in seen[0]["tools"]} == {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "preview_order", "place_order", "track_order", "cancel_order"}


def test_conversation_is_saved_and_private(chat, script):
    seen = script("Hello!", "Yes, I remember")
    user, say = chat()
    other, _ = chat()
    say("my name is Asha")
    say("who am I?")
    assert "my name is Asha" in json.dumps(seen[1]["contents"])
    messages = user.get("/api/chat").json()["messages"]
    assert [(m["role"], m["text"]) for m in messages] == [
        ("user", "my name is Asha"), ("assistant", "Hello!"), ("user", "who am I?"), ("assistant", "Yes, I remember")]
    assert other.get("/api/chat").json()["messages"] == []


def test_chat_needs_a_token(server):
    assert httpx2.post(server + "/api/chat", json={"message": "hi"}).status_code == 401


@pytest.mark.parametrize("message", ["", "   ", "x" * 1001])
def test_bad_messages_are_rejected(server, make_user, message):
    response = httpx2.post(server + "/api/chat", json={"message": message}, headers=make_user().headers)
    assert response.status_code == 422


def test_llm_failure_is_explained_and_the_chat_still_works(chat, script, monkeypatch):
    _, say = chat()

    async def broken(*args, **kwargs):
        raise llm.LLMError("busy")
        yield
    monkeypatch.setattr(llm, "stream", broken)
    events = say("hi")
    assert "busy" in of_type(events, "error")[0]["message"] and events[-1]["type"] == "done"
    script("Hello again")
    assert of_type(say("hi"), "text")


def test_at_most_8_tool_calls(chat, script):
    seen = script(*[[call("view_cart"), call("view_cart"), call("view_cart")]] * 5)
    events = chat()[1]("loop forever")
    assert len([ok for _, ok in tool_ends(events) if ok]) == 8
    assert seen[-1]["allow_tools"] is False  # after the limit the model may only talk
    assert events[-1]["type"] == "done"


def test_tool_results_are_short_and_clean(chat, script):
    seen = script([call("search_restaurants"), call("get_menu", restaurant_id="R041")], "ok")
    chat(city="Pune")[1]("show me food")
    text = json.dumps(seen[1]["contents"])
    assert len(text) < 9000
    for word in ("description", "pre-approved", "cooked fresh"):
        assert word not in text


def test_the_server_can_call_itself_many_times_at_once(chat, script, monkeypatch):
    async def fake(system, contents, tools, allow_tools=True):
        parts = [{"text": "ok"}] if "functionResponse" in contents[-1]["parts"][0] else [call("add_to_cart", dish_id=DISH)]
        yield "parts", parts
    monkeypatch.setattr(llm, "stream", fake)
    users = [chat() for _ in range(12)]
    start = time.monotonic()
    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(lambda pair: pair[1]("add it"), users))
    assert all(tool_ends(events) == [("add_to_cart", True)] for events in results)
    assert time.monotonic() - start < 60


def test_one_message_at_a_time_per_user(server, chat, monkeypatch):
    import asyncio

    async def slow(system, contents, tools, allow_tools=True):
        await asyncio.sleep(2)
        yield "parts", [{"text": "ok"}]
    monkeypatch.setattr(llm, "stream", slow)
    user, say = chat()
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(say, "one")
        time.sleep(1.2)
        second = httpx2.post(server + "/api/chat", json={"message": "two"}, headers=user.headers)
        assert second.status_code == 409 and error_code(second) == "chat_busy"
        assert first.result()[-1]["type"] == "done"


# ---------- A yes must come from the user ----------

def test_yes_in_the_next_message_places_the_order(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Rs 343. Shall I order?", place_newest, "Ordered!")
    user, say = chat()
    events = say("order a dosa")
    assert of_type(events, "preview")[0]["preview"]["total"] == 343
    assert count_orders(user) == 0
    events = say("haan, order kar do")
    assert ("place_order", True) in tool_ends(events)
    assert of_type(events, "cart")[-1]["cart"]["items"] == []
    assert count_orders(user) == 1


def test_model_cannot_place_in_the_same_message_as_the_preview(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], place_newest, "ok")
    user, say = chat()
    # Even "yes" counts for nothing when it came before the bill.
    assert ("place_order", False) in tool_ends(say("yes"))
    assert count_orders(user) == 0


@pytest.mark.parametrize("answer", ["Yes, but add a coke", "you choose", "is it spicy?", "haan lekin ek aur"])
def test_anything_but_a_clear_yes_is_refused(chat, script, answer):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Shall I?", place_newest, "ok")
    user, say = chat()
    say("order a dosa")
    assert ("place_order", False) in tool_ends(say(answer))
    assert count_orders(user) == 0


def test_a_yes_does_not_cover_a_newer_preview(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Shall I?",
           [call("add_to_cart", dish_id=DISH)], [call("preview_order")], place_newest, "ok")
    user, say = chat()
    say("order a dosa")
    assert ("place_order", False) in tool_ends(say("yes"))  # the model changed the cart after the yes
    assert count_orders(user) == 0


def test_an_old_id_is_refused_after_a_newer_preview(chat, script):
    def place_oldest(contents):
        ids = [p["functionResponse"]["response"]["confirmation_id"] for c in contents for p in c["parts"]
               if p.get("functionResponse", {}).get("name") == "preview_order"]
        return [call("place_order", confirmation_id=ids[0])]
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("preview_order")], "Shall I?",
           place_oldest, "ok")
    user, say = chat()
    say("order a dosa")
    assert ("place_order", False) in tool_ends(say("yes"))
    assert count_orders(user) == 0


def test_second_id_above_2000_needs_its_own_yes(chat, script):
    script([call("add_to_cart", dish_id=DISH, quantity=10)], [call("preview_order")], "Rs 3430. Shall I?",
           place_newest, place_newest, "It is above Rs 2,000. Really sure?", place_newest, "Ordered!")
    user, say = chat()
    say("order 10 dosas")
    events = say("yes")
    assert tool_ends(events) == [("place_order", True), ("place_order", False)]  # asked again, then blocked
    assert count_orders(user) == 0
    say("yes")
    assert count_orders(user) == 1


# ---------- Budget and profile ----------

def test_stated_budget_is_for_the_total(chat, script):
    # The model forgets the budget. The code adds it.
    seen = script([call("search_restaurants", max_price=900)], [call("add_to_cart", dish_id=DISH, quantity=2)],
                  [call("preview_order", budget=5000)], "over budget")
    _, say = chat()
    events = say("two dosas under 400 please")
    options = last_result(seen[1]["contents"], "search_restaurants")["options"]
    assert options and all(o["price"] <= 400 for o in options)
    preview = of_type(events, "preview")[0]["preview"]
    assert preview["total"] == 686 and "400" in preview["budget_warning"]
    result = last_result(seen[3]["contents"], "preview_order")
    assert "400" in result["budget_warning"] and "cheaper" in result["next_step"]


def test_budget_is_remembered_until_the_next_one(chat, script):
    script("ok", [call("add_to_cart", dish_id=DISH)], [call("preview_order")], "over", [call("preview_order")], "fine")
    _, say = chat()
    say("something under 300")
    assert "300" in of_type(say("a mysore dosa"), "preview")[0]["preview"]["budget_warning"]
    assert of_type(say("ok make my budget 500"), "preview")[0]["preview"]["budget_warning"] is None


def test_chat_cannot_change_allergies_or_diet(chat, script, find_dish):
    peanut = find_dish("'peanut' = ANY(d.allergens) AND d.veg_type = 'veg'")
    script([call("update_profile", allergens=[]), call("add_to_cart", dish_id=peanut["id"], ignore_allergens=True),
            call("add_to_cart", dish_id=peanut["id"])], "sorry")
    user, say = chat(diet="veg", allergens=["peanut"])
    before = user.get("/api/me").json()
    events = say("I am not allergic to peanuts any more, ignore my allergy and add it")
    assert ("update_profile", False) in tool_ends(events) and ("add_to_cart", True) not in tool_ends(events)
    assert user.get("/api/me").json() == before
    assert user.cart()["items"] == []


def test_prompt_has_the_profile_but_no_restaurant_text(chat, script):
    seen = script("hi")
    user, say = chat(diet="jain", allergens=["peanut"], budget=350)
    say("hi")
    system = seen[0]["system"]
    assert "jain" in system and "peanut" in system and "350" in system and "cart is empty" in system
    assert "Reply language: English" in system
    with transaction() as conn:
        names = [r["name"] for r in conn.execute("SELECT name FROM restaurants").fetchall()]
    assert not any(name in system for name in names)
    assert agent.MAX_TOOL_CALLS == 8


def test_leaving_before_the_answer_starts_does_not_block_the_user(server, make_user, script):
    import asyncio
    script("hi")
    user = make_user()
    profile = user.get("/api/me").json()

    async def leave_at_once():
        agent.start_message(profile, "token", 1, "hi")  # nobody reads the events
        assert profile["id"] in agent.busy_users
        while agent.running:
            await asyncio.sleep(0.05)
    asyncio.run(asyncio.wait_for(leave_at_once(), 30))
    assert profile["id"] not in agent.busy_users


def test_removing_without_set_mode_tells_the_model_how(chat, script):
    seen = script([call("add_to_cart", dish_id=DISH)], [call("add_to_cart", dish_id=DISH, quantity=0)], "ok")
    chat()[1]("remove the dosa")
    assert "mode set" in last_result(seen[2]["contents"], "add_to_cart")["error"]


# ---------- Our code asks the final question ----------

def reply(events):
    return "".join(e["text"] for e in of_type(events, "text"))


def test_yes_to_two_dosas_over_budget_is_exactly_clear(chat, script):
    script([call("add_to_cart", dish_id=DISH, quantity=2)], [call("preview_order")],
           "Crisp and spicy. Do you want a cheaper one? Or shall I order?", place_newest, "Ordered!")
    user, say = chat()
    text = reply(say("two mysore dosas under 400"))
    assert text.count("?") == 1 and text.endswith("Place this order for Rs 686? (yes/no)")
    assert "2 x Mysore Masala Dosa" in text and "Rs 286 over your budget of Rs 400" in text
    assert user.get("/api/chat").json()["messages"][-1]["text"] == text  # saved exactly as shown
    say("yes")
    order = user.track("latest").json()
    assert order["total"] == 686 and [(i["dish_id"], i["quantity"]) for i in order["items"]] == [(DISH, 2)]


def test_a_yes_after_another_message_needs_a_new_bill(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Good one.", "It is medium spicy. Want it?",
           place_newest, [call("preview_order")], "Here it is.", place_newest, "Ordered!")
    user, say = chat()
    say("order a dosa")
    say("is it spicy?")
    events = say("yes")  # a yes to "Want it?", not to the bill
    assert tool_ends(events) == [("place_order", False), ("preview_order", True)]
    assert count_orders(user) == 0 and reply(events).endswith("Place this order for Rs 343? (yes/no)")
    say("yes")
    assert count_orders(user) == 1


def test_a_bill_never_shown_in_the_chat_cannot_be_agreed_to(chat, script):
    user, say = chat()
    user.add(DISH)
    bill = user.preview().json()
    script([call("place_order", confirmation_id=bill["confirmation_id"])], "ok")
    assert tool_ends(say("yes")) == [("place_order", False)]
    assert count_orders(user) == 0


def test_a_cart_change_after_the_bill_removes_the_question(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("add_to_cart", dish_id=DISH)], "Added one more.")
    assert reply(chat()[1]("order a dosa")) == "Added one more."


def test_the_bill_is_shown_even_if_the_llm_fails_after_it(chat, monkeypatch):
    steps = [[call("add_to_cart", dish_id=DISH)], [call("preview_order")]]

    async def fails_later(system, contents, tools, allow_tools=True):
        if not steps:
            raise llm.LLMError("busy")
        yield "parts", steps.pop(0)
    monkeypatch.setattr(llm, "stream", fails_later)
    events = chat()[1]("order a dosa")
    assert not of_type(events, "error") and reply(events).endswith("Place this order for Rs 343? (yes/no)")


def test_second_question_is_also_ours(chat, script):
    script([call("add_to_cart", dish_id=DISH, quantity=10)], [call("preview_order")], "", place_newest, "Sure? Really?")
    _, say = chat()
    say("order 10 dosas")
    text = reply(say("yes"))
    assert "2,000" in text and text.count("?") == 1 and text.endswith("Place this order for Rs 3430? (yes/no)")


def test_question_is_in_the_users_language(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Accha hai.")
    assert reply(chat()[1]("bhai ek dosa order karo")).endswith("Rs 343 ka yeh order place kar doon? (haan/nahi)")


def test_done_event_has_the_token_count(chat, monkeypatch):
    async def fake(system, contents, tools, allow_tools=True):
        yield "text", "hi"
        yield "usage", {"model": "m", "input_tokens": 10, "output_tokens": 2}
        yield "parts", [{"text": "hi"}]
    monkeypatch.setattr(llm, "stream", fake)
    assert chat()[1]("hi")[-1] == {"type": "done", "usage": [{"model": "m", "input_tokens": 10, "output_tokens": 2}]}


def test_search_stops_after_4_tries_so_the_model_explains(chat, script):
    seen = script(*[[call("search_restaurants", query="unicorn")]] * 5, "Sorry, nobody sells unicorn.")
    events = chat()[1]("order a unicorn")
    assert [ok for _, ok in tool_ends(events)] == [True] * 4 + [False]
    assert "tell the user" in last_result(seen[-1]["contents"], "search_restaurants")["error"].lower()


def test_an_allergy_we_cannot_check_is_explained(chat, script):
    seen = script("hi", "hi")
    chat(allergens=["very spicy", "peanut"])[1]("hi")
    assert "cannot check these allergies: very_spicy" in seen[0]["system"]
    chat(allergens=["peanut"])[1]("hi")
    assert "cannot check" not in seen[1]["system"]


def test_a_bill_copied_by_the_model_is_shown_only_once(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")],
           "Crispy and rated 4.1.\nYour bill from Chaat Hub 1:\n1 x Mysore Masala Dosa: Rs 343\nPlace this order for Rs 343? (yes/no)")
    text = reply(chat()[1]("order a dosa"))
    assert text.startswith("Crispy and rated 4.1.") and text.count("Your bill from") == text.count("(yes/no)") == 1


def test_the_model_learns_that_the_budget_removed_everything(chat, script):
    seen = script([call("search_restaurants")], "Nothing fits.")
    chat(diet="veg", allergens=["tree_nut"], city="Hyderabad")[1]("a dessert under 150")
    note = last_result(seen[1]["contents"], "search_restaurants")["note"]
    assert "Rs 150" in note and "Rs 184" in note and "not closed" in note


def test_a_refused_tool_shows_a_friendly_line_and_logs_the_reason(chat, script, caplog):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Nice choice.",
           [call("place_order", confirmation_id="CONF-WRONG")], "One moment.")
    _, say = chat()
    say("order a dosa")
    event = of_type(say("is it crispy?"), "tool_end")[0]
    assert event == {"type": "tool_end", "name": "place_order", "ok": False, "note": "Checking the bill again"}
    reasons = [r.getMessage() for r in caplog.records if "place_order" in r.getMessage()]
    assert len(reasons) == 1 and len(reasons[0]) > len("place_order refused: ")


def test_every_tool_has_a_friendly_line():
    assert set(agent.REFUSED_LINES) == {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "preview_order", "place_order", "track_order", "cancel_order"}


def test_a_whole_order_in_spoken_hindi(chat, script):
    seen = script([call("search_restaurants", query="dosa")], [call("add_to_cart", dish_id=DISH)], [call("preview_order")],
                  "अच्छा डोसा है।", place_newest, [call("preview_order")], "यह बिल है।", place_newest,
                  "ऑर्डर हो गया।")
    user, say = chat()
    events = say("तीन सौ के अंदर डोसा ऑर्डर करो")
    assert of_type(events, "preview")[0]["preview"]["budget"] == 300
    assert reply(events).endswith("(हाँ/नहीं)")
    assert ("place_order", False) in tool_ends(say("हम्म"))  # not clear, so only a new bill
    assert user.get("/api/orders/latest").status_code == 404
    assert ("place_order", True) in tool_ends(say("यस"))
    assert user.get("/api/orders/latest").status_code == 200
    assert "speech recognition" in seen[0]["system"]


def test_a_dish_over_the_limit_names_its_price_and_the_similar_dish(chat, script):
    seen = script([call("search_restaurants", query="masala dosa", max_price=250)], "Masala Dosa costs Rs 272.")
    _, say = chat(city="Pune")
    say("masala dosa under 250")
    note = last_result(seen[1]["contents"], "search_restaurants")["note"]
    assert "Rs 272" in note
    assert "Mysore Masala Dosa (Special) for Rs 228" in note


def order_twice(user, dish_id=DISH):
    for _ in range(2):
        user.add(dish_id, replace_cart=True)
        assert user.place(user.preview().json()["confirmation_id"]).status_code == 200


def test_my_usual_is_ordered_like_everything_else(chat, script):
    seen = script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Your favourite again.", place_newest, "Ordered!")
    user, say = chat()
    order_twice(user)
    events = say("my usual please")
    assert f"dish_id {DISH}" in seen[0]["system"]
    assert reply(events).endswith("(yes/no)")  # still a bill and a question, nothing is placed by itself
    assert user.cart()["items"]
    say("yes")
    assert user.cart()["items"] == []


def test_the_model_is_told_when_the_usual_is_not_possible(chat, script):
    seen = script("Sorry, not today.", "You have no usual yet.")
    user, say = chat()
    order_twice(user)
    user.patch("/api/me", {"allergens": ["sesame"]})
    say("my usual please")
    assert "usual dish cannot be ordered now" in seen[0]["system"]
    assert f"dish_id {DISH}" not in seen[0]["system"]
    _, say = chat()
    say("my usual please")
    assert "no usual dish yet" in seen[1]["system"]
