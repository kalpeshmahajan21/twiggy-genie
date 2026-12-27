"""The chat agent on a real server, with a fake LLM that follows a script."""
import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor

import httpx2
import pytest

from app import agent, chat_store, llm
from app.db import transaction
from tests.conftest import error_code
from tests.test_orders import count_orders

DISH = "D0001"  # Mysore Masala Dosa, Rs 343


def call(name, **args):
    return {"functionCall": {"name": name, "args": args, "id": name}}


def user_id(user):
    return user.get("/api/me").json()["id"]


def chat_of(user):
    """The user with the newest chat, as the functions of chat_store.py want it."""
    return chat_store.open_chat({"id": user_id(user)})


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
    assert [e["type"] for e in events] == ["model", "tool_start", "tool_end", "cart", "text", "done"]
    assert of_type(events, "cart")[0]["cart"] == user.get("/api/cart/screen").json()
    assert {t["name"] for t in seen[0]["tools"]} == {
        "show_care_message",  # only inside our chat, see mood.py. The MCP server still has 8 tools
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
    events = say("tell me a story")
    assert "busy" in of_type(events, "error")[0]["message"] and events[-1]["type"] == "done"
    script("Hello again")
    assert of_type(say("tell me a story"), "text")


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
    events = say("order a tasty dosa")
    assert of_type(events, "preview")[0]["preview"]["total"] == 343
    assert count_orders(user) == 0
    events = say("haan, order kar do")
    assert ("place_order", True) in tool_ends(events)
    assert of_type(events, "cart")[-1]["cart"]["items"] == []
    assert count_orders(user) == 1


def test_model_cannot_place_in_the_same_message_as_the_preview(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], place_newest, "ok")
    user, say = chat()
    # Even "yes" counts for nothing when it came before the bill. The question keeps the model going after the preview.
    assert ("place_order", False) in tool_ends(say("yes, is it spicy?"))
    assert count_orders(user) == 0


@pytest.mark.parametrize("answer", ["Yes, but add a coke", "you choose", "is it spicy?", "haan lekin ek aur"])
def test_anything_but_a_clear_yes_is_refused(chat, script, answer):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], place_newest, "ok")
    user, say = chat()
    say("order a tasty dosa")
    assert ("place_order", False) in tool_ends(say(answer))
    assert count_orders(user) == 0


def test_when_the_model_orders_without_a_yes_our_code_asks_again(chat, script):
    """The model once asked in its own words after a refused order. Then no bill was open, and a yes could not count."""
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], place_newest, "Total Rs 343. Kya main place kar doon?")
    user, say = chat()
    say("order a tasty dosa")
    events = say("tasty dosa order karo")
    assert of_type(events, "preview"), "the screen must open the bill"
    assert reply(events).endswith("Total ₹343 hai. Order kar doon?") and "Kya main" not in reply(events)
    assert count_orders(user) == 0
    say("haan")
    assert count_orders(user) == 1


def test_a_yes_does_not_cover_a_newer_preview(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    user, say = chat()
    say("order a dosa")
    chat_store.save(chat_of(user), ("user", [{"text": "yes"}]))
    user.add(DISH)
    newer = user.preview().json()["confirmation_id"]  # the cart changed after the yes
    assert "not answered this bill" in chat_store.why_not_place(chat_of(user), newer)
    assert chat_store.agreed_bill(chat_of(user)) is None


def test_an_old_id_is_refused_after_a_newer_preview(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("preview_order")], "Shall I?")
    user, say = chat()
    old, new = [e["preview"]["confirmation_id"] for e in of_type(say("order a dosa, is it good?"), "preview")]
    chat_store.save(chat_of(user), ("user", [{"text": "yes"}]))
    assert "not the newest" in chat_store.why_not_place(chat_of(user), old)
    assert chat_store.agreed_bill(chat_of(user)) == new


def test_second_id_above_2000_needs_its_own_yes(chat, script):
    script([call("add_to_cart", dish_id=DISH, quantity=10)], [call("preview_order")], "Rs 3430. Shall I?",
           place_newest, place_newest, "It is above Rs 2,000. Really sure?", place_newest, "Ordered!")
    user, say = chat()
    say("order 10 dosas")
    events = say("yes")
    assert tool_ends(events) == [("place_order", True)]  # asked again, nothing is placed
    assert count_orders(user) == 0
    say("yes")
    assert count_orders(user) == 1


# ---------- Budget and profile ----------

def test_stated_budget_is_for_the_total(chat, script):
    # The model forgets the budget. The code adds it.
    seen = script([call("search_restaurants", max_price=900)], [call("add_to_cart", dish_id=DISH, quantity=2)],
                  [call("preview_order", budget=5000)])
    _, say = chat()
    events = say("two tasty dosas under 400 please")
    options = last_result(seen[1]["contents"], "search_restaurants")["options"]
    assert options and all(o["price"] <= 400 for o in options)
    preview = of_type(events, "preview")[0]["preview"]
    assert preview["total"] == 686 and "400" in preview["budget_warning"]
    assert "₹286 over your budget of ₹400" in reply(events)


@pytest.mark.parametrize("max_price, highest", [("300", 300), ("900", 400), ("cheap", 400), (None, 400)])
def test_a_price_from_the_model_can_be_text(chat, script, max_price, highest):
    # Sarvam writes numbers as text. That once crashed the chat.
    seen = script([call("search_restaurants", query="dosa", max_price=max_price)], "ok")
    events = chat()[1]("is there a dosa under 400?")
    assert tool_ends(events) == [("search_restaurants", True)]
    options = last_result(seen[1]["contents"], "search_restaurants")["options"]
    assert options and all(option["price"] <= highest for option in options)


def test_budget_is_remembered_until_the_next_one(chat, script):
    script("ok", [call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("preview_order")])
    _, say = chat()
    say("something nice under 300")
    assert "300" in of_type(say("a tasty mysore dosa"), "preview")[0]["preview"]["budget_warning"]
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
    say("tell me a story")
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
    text = reply(say("two tasty mysore dosas under 400"))
    assert text.count("?") == 1 and text.endswith("Total ₹686. Shall I place the order?")
    assert "₹286 over your budget of ₹400" in text
    assert user.get("/api/chat").json()["messages"][-1]["text"] == text  # saved exactly as shown
    say("yes")
    order = user.track("latest").json()
    assert order["total"] == 686 and [(i["dish_id"], i["quantity"]) for i in order["items"]] == [(DISH, 2)]


def test_a_side_question_brings_the_bill_back(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "It is medium spicy. Want it?")
    user, say = chat()
    old = of_type(say("order a tasty dosa"), "preview")[0]["preview"]["confirmation_id"]
    events = say("is it spicy?")  # the model only answers. Our code shows the bill again
    assert tool_ends(events) == [("preview_order", True)]
    assert of_type(events, "preview")[0]["preview"]["confirmation_id"] != old
    text = reply(events)
    assert text.startswith("It is medium spicy.") and text.endswith("Total ₹343. Shall I place the order?")
    assert text.count("?") == 1  # "Want it?" is gone, so a yes can only answer our question
    assert user.get("/api/chat").json()["messages"][-1]["text"] == text
    say("yes")
    assert count_orders(user) == 1


def test_the_bill_is_shown_once_if_the_model_shows_it_too(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("preview_order")], "It is medium spicy.")
    _, say = chat()
    say("order a tasty dosa")
    events = say("is it spicy?")
    assert tool_ends(events) == [("preview_order", True)] and reply(events).count("Shall I place the order?") == 1


@pytest.mark.parametrize("answer", ["no", "nahi", "leave it"])
def test_a_no_does_not_bring_the_bill_back(chat, script, answer):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    _, say = chat()
    say("order a tasty dosa")
    events = say(answer)  # our own code answers, see test_live_bugs.py
    assert tool_ends(events) == [] and of_type(events, "preview") == [] and "343" not in reply(events)


def test_a_question_without_an_open_bill_gets_only_an_answer(chat, script):
    script("Yes, many are open.", [call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    _, say = chat()
    assert reply(say("is anything open?")) == "Yes, many are open."
    say("order a tasty dosa")
    say("yes")
    script("Yes, very hot.")
    assert reply(say("will the food be hot?")) == "Yes, very hot."  # this bill is already ordered


def test_a_changed_cart_after_a_question_does_not_get_the_old_question(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")],
           [call("add_to_cart", dish_id=DISH)], "Added one more.")
    _, say = chat()
    say("order a dosa")
    assert reply(say("can you add one more?")) == "Added one more."


def test_the_answer_is_still_given_when_the_bill_is_not_possible_any_more(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "It is medium spicy.")
    user, say = chat()
    say("order a tasty dosa")
    user.patch("/api/me", {"allergens": ["sesame"]})  # now this dish is blocked
    events = say("is it spicy?")
    assert tool_ends(events) == [("preview_order", False)] and reply(events) == "It is medium spicy."


def test_a_bill_never_shown_in_the_chat_cannot_be_agreed_to(chat, script):
    user, say = chat()
    user.add(DISH)
    bill = user.preview().json()
    script([call("place_order", confirmation_id=bill["confirmation_id"])], "ok")
    assert tool_ends(say("yes")) == [("place_order", False), ("preview_order", True)]  # refused, and now the bill is shown
    assert count_orders(user) == 0


def test_a_cart_change_after_the_bill_removes_the_question(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("add_to_cart", dish_id=DISH)], "Added one more.")
    assert reply(chat()[1]("order a dosa, is it good?")) == "Added one more."


def test_the_bill_is_shown_even_if_the_llm_fails_after_it(chat, monkeypatch):
    steps = [[call("add_to_cart", dish_id=DISH)], [call("preview_order")]]

    async def fails_later(system, contents, tools, allow_tools=True):
        if not steps:
            raise llm.LLMError("busy")
        yield "parts", steps.pop(0)
    monkeypatch.setattr(llm, "stream", fails_later)
    events = chat()[1]("order a dosa, is it good?")
    assert not of_type(events, "error") and reply(events).endswith("Total ₹343. Shall I place the order?")


def test_second_question_is_also_ours(chat, script):
    script([call("add_to_cart", dish_id=DISH, quantity=10)], [call("preview_order")], "", place_newest, "Sure? Really?")
    _, say = chat()
    say("order 10 tasty dosas")
    text = reply(say("yes"))
    assert "2,000" in text and text.count("?") == 1 and text.endswith("Total ₹3,430. Shall I place the order?")


def test_question_is_in_the_users_language(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Accha hai.")
    assert reply(chat()[1]("bhai ek tasty dosa order karo")).endswith("Total ₹343 hai. Order kar doon?")


def test_done_event_has_the_token_count(chat, monkeypatch):
    async def fake(system, contents, tools, allow_tools=True):
        yield "text", "hi"
        yield "usage", {"model": "m", "input_tokens": 10, "output_tokens": 2}
        yield "parts", [{"text": "hi"}]
    monkeypatch.setattr(llm, "stream", fake)
    done = chat()[1]("tell me a story")[-1]
    assert done.pop("timing")["all"] >= 0
    assert done == {"type": "done", "usage": [{"model": "m", "input_tokens": 10, "output_tokens": 2}]}


def test_search_stops_after_4_tries_so_the_model_explains(chat, script):
    seen = script(*[[call("search_restaurants", query="unicorn")]] * 5, "Sorry, nobody sells unicorn.")
    events = chat()[1]("order a unicorn")
    assert [ok for _, ok in tool_ends(events)] == [True] * 4 + [False]
    assert "tell the user" in last_result(seen[-1]["contents"], "search_restaurants")["error"].lower()


def test_an_allergy_we_cannot_check_is_explained(chat, script):
    seen = script("hi", "hi")
    chat(allergens=["very spicy", "peanut"])[1]("tell me a story")
    assert "cannot check these allergies: very_spicy" in seen[0]["system"]
    chat(allergens=["peanut"])[1]("tell me a story")
    assert "cannot check" not in seen[1]["system"]


def test_a_bill_copied_by_the_model_is_shown_only_once(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")],
           "Crispy and rated 4.1.\nYour bill from Chaat Hub 1:\n1 x Mysore Masala Dosa: Rs 343\nTotal ₹343. Shall I place the order?")
    text = reply(chat()[1]("order a dosa, is it good?"))
    assert text.startswith("Crispy and rated 4.1.") and "Your bill from" not in text and text.count("?") == 1


def test_a_bill_in_the_models_own_words_is_removed_too(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")],
           "Crispy and rated 4.1. Your bill:\n1 x Mysore Masala Dosa: Rs 343\nTotal: Rs 343.")
    text = reply(chat()[1]("order a dosa, is it good?"))
    assert text.startswith("Crispy and rated 4.1.") and text.count("Total") == 1


def test_the_model_learns_that_the_budget_removed_everything(chat, script):
    seen = script([call("search_restaurants")], "Nothing fits.")
    chat(diet="veg", allergens=["tree_nut"], city="Hyderabad")[1]("a tasty dessert under 150")
    note = last_result(seen[1]["contents"], "search_restaurants")["note"]
    assert "Rs 150" in note and "Rs 184" in note and "not closed" in note


def test_a_refused_tool_shows_a_friendly_line_and_logs_the_reason(chat, script, caplog):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")],
           [call("place_order", confirmation_id="CONF-WRONG")], "One moment.")
    _, say = chat()
    say("order a tasty dosa")
    event = of_type(say("is it crispy?"), "tool_end")[0]
    assert event == {"type": "tool_end", "name": "place_order", "ok": False, "note": "Checking the bill again"}
    reasons = [r.getMessage() for r in caplog.records if "place_order refused" in r.getMessage()]
    assert len(reasons) == 1 and len(reasons[0]) > len("place_order refused: ")


def test_every_tool_has_a_friendly_line():
    assert set(agent.REFUSED_LINES) == {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "preview_order", "place_order", "track_order", "cancel_order"}


def test_a_whole_order_in_spoken_hindi(chat, script):
    seen = script([call("search_restaurants", query="dosa")], [call("add_to_cart", dish_id=DISH)], [call("preview_order")],
                  place_newest, [call("preview_order")])
    user, say = chat()
    events = say("तीन सौ के अंदर दो टेस्टी डोसा ऑर्डर करो")
    assert of_type(events, "preview")[0]["preview"]["budget"] == 300
    assert reply(events).endswith("Order कर दूँ?")
    assert ("place_order", False) in tool_ends(say("हम्म"))  # not clear, so only a new bill
    assert user.get("/api/orders/latest").status_code == 404
    assert ("place_order", True) in tool_ends(say("यस"))
    assert user.get("/api/orders/latest").status_code == 200
    assert "speech recognition" in seen[0]["system"]


def test_a_dish_over_the_limit_names_its_price_and_the_similar_dish(chat, script):
    seen = script([call("search_restaurants", query="masala dosa", max_price=250)], "Masala Dosa costs Rs 272.")
    _, say = chat(city="Pune")
    say("a tasty masala dosa under 250")
    note = last_result(seen[1]["contents"], "search_restaurants")["note"]
    assert "Rs 272" in note
    assert "Mysore Masala Dosa (Special) for Rs 228" in note


def order_twice(user, dish_id=DISH):
    for _ in range(2):
        user.add(dish_id, replace_cart=True)
        assert user.place(user.preview().json()["confirmation_id"]).status_code == 200


def test_my_usual_is_ordered_like_everything_else(chat, script):
    seen = script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], place_newest, "Ordered!")
    user, say = chat()
    order_twice(user)
    events = say("my usual please")
    assert f"dish_id {DISH}" in seen[0]["system"]
    assert reply(events).endswith("Shall I place the order?")  # still a bill and a question, nothing is placed by itself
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


# ---------- A clear yes does not need the model ----------

@pytest.fixture
def no_ai(monkeypatch):
    """Every model is out. Counts how often we asked."""
    def setup():
        asked = []

        async def out(*args, **kwargs):
            asked.append(args)
            raise llm.LLMError("every model has reached its limit")
            yield
        monkeypatch.setattr(llm, "stream", out)
        return asked
    return setup


def order_a_dosa(chat, script, message="order a tasty dosa", quantity=1):
    script([call("add_to_cart", dish_id=DISH, quantity=quantity)], [call("preview_order")])
    user, say = chat()
    say(message)
    return user, say


def test_a_clear_yes_places_the_order_without_the_model(chat, script, no_ai):
    user, say = order_a_dosa(chat, script)
    asked = no_ai()
    events = say("yes")
    assert asked == []
    assert [e["type"] for e in events] == ["tool_start", "tool_end", "cart", "text", "rest", "done"]  # the tool step is still shown
    assert tool_ends(events) == [("place_order", True)] and reply(events).startswith("Your order is placed!")
    assert count_orders(user) == 1
    assert user.get("/api/chat").json()["messages"][-1]["text"] == reply(events)


def test_the_reply_after_a_yes_is_in_the_users_language(chat, script):
    _, say = order_a_dosa(chat, script, "मुझे टेस्टी डोसा चाहिए")
    assert "Order हो गया" in reply(say("हाँ मंगवा दो"))


def test_two_yeses_above_2000_work_without_the_model(chat, script, no_ai):
    user, say = order_a_dosa(chat, script, "order 10 tasty dosas", quantity=10)
    asked = no_ai()
    text = reply(say("yes"))
    assert "2,000" in text and text.endswith("Total ₹3,430. Shall I place the order?")
    assert count_orders(user) == 0
    say("yes")
    assert count_orders(user) == 1 and asked == []


def test_a_second_yes_works_after_the_first_one_failed(chat, script, monkeypatch):
    user, say = order_a_dosa(chat, script)
    real = agent.call_tool

    async def broken(*args):
        raise RuntimeError("the connection was lost")
    monkeypatch.setattr(agent, "call_tool", broken)
    assert of_type(say("yes"), "error")
    assert count_orders(user) == 0
    monkeypatch.setattr(agent, "call_tool", real)
    say("haan")
    assert count_orders(user) == 1
    say("yes")  # one more yes orders nothing new
    assert count_orders(user) == 1


@pytest.mark.parametrize("after_the_bill, allowed", [
    (["yes"], True), (["yes", "haan"], True), (["yes", "yes", "ok"], True),
    (["is it spicy?", "yes"], False), (["yes", "but no onions"], False), (["yes", "no", "yes"], False),
    (["yes", "ASSISTANT", "yes"], False), (["ASSISTANT", "yes"], False),
])
def test_which_yes_counts_after_a_bill(chat, script, after_the_bill, allowed):
    user, _ = order_a_dosa(chat, script)
    for text in after_the_bill:
        role = "model" if text == "ASSISTANT" else "user"
        chat_store.save(chat_of(user), (role, [{"text": "Do you want fries too?" if role == "model" else text}]))
    assert (chat_store.agreed_bill(chat_of(user)) is not None) == allowed


def test_when_the_order_is_refused_the_model_takes_over(chat, script):
    user, say = order_a_dosa(chat, script)
    user.add(DISH)  # the cart changed on another page, so the bill is old
    seen = script([call("preview_order")], "The bill has changed.")
    events = say("yes")
    assert tool_ends(events) == [("place_order", False), ("preview_order", True)]
    assert "error" in last_result(seen[0]["contents"], "place_order")
    assert count_orders(user) == 0 and reply(events).endswith("Total ₹686. Shall I place the order?")


# ---------- Without AI ----------

def test_without_ai_we_say_so_and_still_search(chat, no_ai):
    no_ai()
    events = chat(city="Pune", diet="veg")[1]("order something like a masala dosa under 400 please")
    assert "AI" in of_type(events, "error")[0]["message"]
    assert tool_ends(events) == [("search_restaurants", True)]
    assert "Masala Dosa" in reply(events) and " from " in reply(events) and "Rs " in reply(events)


@pytest.mark.parametrize("message, word", [("bhai kuch accha khana do", "abhi"), ("मुझे टेस्टी डोसा चाहिए", "अभी"), ("a tasty dosa", "right now")])
def test_the_ai_message_is_in_the_users_language(chat, no_ai, message, word):
    no_ai()
    assert word in of_type(chat()[1](message), "error")[0]["message"]


def test_hindi_dish_names_work_without_ai(chat, no_ai):
    no_ai()
    _, say = chat()
    assert "Masala Dosa" in reply(say("एक टेस्टी मसाला डोसा चाहिए"))


def test_a_whole_order_without_ai(chat, no_ai):
    asked = no_ai()
    user, say = chat(city="Pune", diet="veg")
    line = next(line for line in reply(say("tasty masala dosa")).split("\n") if line.startswith("- "))
    dish = line.removeprefix("- ").split(":")[0]  # the user copies what we told them to write
    events = say("2 " + dish)
    assert tool_ends(events)[-2:] == [("add_to_cart", True), ("preview_order", True)]
    assert reply(events).endswith("Shall I place the order?")
    assert [item["quantity"] for item in user.cart()["items"]] == [2]
    assert "2 x" in reply(say("show my cart"))
    before = len(asked)
    assert ("place_order", False) not in tool_ends(say("bill please"))
    say("yes")
    assert count_orders(user) == 1 and len(asked) == before + 1  # only "bill please" asked the model, the yes did not
    assert "minutes" in reply(say("where is my order"))


def test_without_ai_the_allergy_and_budget_checks_stay(chat, no_ai, find_dish):
    no_ai()
    peanut = find_dish("'peanut' = ANY(d.allergens) AND d.veg_type = 'veg' AND r.is_open")
    with transaction() as conn:
        place = conn.execute("SELECT name, city FROM restaurants WHERE id = %s", (peanut["restaurant_id"],)).fetchone()
    user, say = chat(allergens=["peanut"], city=place["city"])
    events = say(f"{peanut['name']} from {place['name']}")
    assert ("add_to_cart", True) not in tool_ends(events) and user.cart()["items"] == []


def test_a_no_without_ai_orders_nothing(chat, script, no_ai):
    user, say = order_a_dosa(chat, script)
    no_ai()
    assert ("place_order", True) not in tool_ends(say("nahi"))
    assert count_orders(user) == 0


def test_an_ai_failure_after_adding_does_not_add_twice(chat, monkeypatch):
    steps = [[call("add_to_cart", dish_id=DISH)]]

    async def fails_later(*args, **kwargs):
        if not steps:
            raise llm.LLMError("busy")
        yield "parts", steps.pop(0)
    monkeypatch.setattr(llm, "stream", fails_later)
    user, say = chat()
    events = say("a tasty mysore masala dosa")
    assert user.cart()["items"][0]["quantity"] == 1
    assert reply(events).endswith("Total ₹343. Shall I place the order?")


# ---------- 100 messages a day ----------

def test_100_messages_a_day_for_each_user(server, chat, script):
    script("hi", "hi")
    user, say = chat()
    say("tell me a story")
    with transaction() as conn:
        conn.execute("UPDATE chat_usage SET messages = 99 WHERE user_id = %s", (user_id(user),))
    say("the last one")
    httpx2.delete(server + "/api/chat", headers=user.headers)  # a new chat does not give new messages
    response = httpx2.post(server + "/api/chat", json={"message": "one more"}, headers=user.headers)
    assert response.status_code == 429 and error_code(response) == "daily_limit"
    assert "100" in response.text
    assert chat()[1]("tell me a story")  # another user is not affected
    with transaction() as conn:
        conn.execute("UPDATE chat_usage SET day = day - 1 WHERE user_id = %s", (user_id(user),))
    script("hi")
    say("a new day")


# ---------- Faults from the voice test ----------

def test_the_model_learns_that_the_city_has_no_such_dish(chat, script):
    seen = script([call("search_restaurants", query="biryani", max_price=300)], "Sorry, no biryani in Pune.")
    chat(city="Pune")[1]("Tasty biryani under 300")
    assert "not the price" in last_result(seen[1]["contents"], "search_restaurants")["note"]


def test_without_ai_the_real_reason_is_given_too(chat, no_ai):
    no_ai()
    text = reply(chat(city="Pune")[1]("tasty Biryani under 300"))
    assert "Pune" in text and "biryani" in text and "budget" not in text


def test_a_male_verb_split_over_two_pieces_is_corrected(chat, script):
    script([{"text": "मैं ऑर्डर कर सक"}, {"text": "ता हूँ। और कुछ?"}])
    user, say = chat()
    assert reply(say("टेस्टी डोसा")) == "मैं ऑर्डर कर सकती हूँ। और कुछ?"
    assert "सकती" in user.get("/api/chat").json()["messages"][-1]["text"]


def test_genie_is_told_to_speak_as_a_woman(chat, script):
    seen = script("Hi")
    chat()[1]("tell me a story")
    assert "सकती हूँ" in seen[0]["system"]


@pytest.mark.parametrize("message", ["मुझे टेस्टी डोसा चाहिए", "bhai kuch khana do"])
def test_our_own_lines_are_female(chat, no_ai, message):
    no_ai()
    text = of_type(chat()[1](message), "error")[0]["message"]
    assert "sakti hoon" in text or "सकती हूँ" in text


# ---------- Speed ----------

def test_the_bill_comes_without_another_model_call(chat, script):
    seen = script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Never asked for.")
    events = chat()[1]("order a tasty dosa")
    assert len(seen) == 2
    assert reply(events).startswith("Total ₹") and reply(events).endswith("Shall I place the order?")


def test_a_question_next_to_an_order_is_answered_before_the_bill(chat, script):
    seen = script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "It is medium spicy.")
    text = reply(chat()[1]("order a dosa, is it spicy?"))
    assert len(seen) == 3 and text.startswith("It is medium spicy.") and text.endswith("Shall I place the order?")


@pytest.fixture
def slow_model(monkeypatch):
    """After the given steps, the model never answers again. Returns a list: how long we waited for it, in seconds."""
    def setup(*steps):
        steps, waited = list(steps), []

        async def fake_stream(*args, **kwargs):
            if not steps:
                start = time.monotonic()
                try:
                    await asyncio.sleep(60)
                finally:
                    waited.append(time.monotonic() - start)
            yield "parts", steps.pop(0)
        monkeypatch.setattr(llm, "stream", fake_stream)
        monkeypatch.setattr(agent, "AI_SECONDS", 1)
        return waited
    return setup


def test_the_limit_for_one_message_is_twelve_seconds():
    assert agent.AI_SECONDS == 12


@pytest.mark.parametrize("message, words", [("a tasty masala dosa", "Which one?"), ("bhai tasty masala dosa chahiye", "Kaun sa chahiye?"),
                                            ("टेस्टी मसाला डोसा चाहिए", "कौन सा चाहिए?")])
def test_a_slow_message_ends_with_what_our_code_can_do(chat, slow_model, message, words):
    waited = slow_model()
    events = chat()[1](message)
    assert sum(waited) < 2  # only the model. A database far away makes the rest slower
    assert of_type(events, "error") == [] and reply(events).endswith(words)
    assert "Masala Dosa" in str(of_type(events, "dishes"))


def test_a_slow_message_never_loses_the_cart(chat, slow_model):
    slow_model([call("add_to_cart", dish_id=DISH)])
    user, say = chat()
    text = reply(say("order a tasty dosa"))
    assert [item["dish_id"] for item in user.cart()["items"]] == [DISH]
    assert text.endswith("Total ₹343. Shall I place the order?")
    say("yes")
    assert count_orders(user) == 1


def test_a_tool_that_is_running_is_never_cut_off(chat, slow_model, monkeypatch):
    slow_model([call("add_to_cart", dish_id=DISH)])
    real = agent.call_tool

    async def slow_tool(*args):
        await asyncio.sleep(1.5)
        return await real(*args)
    monkeypatch.setattr(agent, "call_tool", slow_tool)
    user, say = chat()
    assert reply(say("order a tasty dosa")).endswith("Shall I place the order?")
    assert [item["dish_id"] for item in user.cart()["items"]] == [DISH]


def test_the_time_of_every_step_is_logged_without_user_text(chat, script, caplog):
    caplog.set_level("INFO", logger="cravegenie")
    script([call("search_restaurants", query="unicorn", max_price="secret")], "Sorry.")
    chat()[1]("a unicorn please")
    lines = [r.getMessage() for r in caplog.records]
    assert any(line.startswith("time tool search_restaurants") for line in lines)
    assert any(line.startswith("time message") for line in lines)
    assert "unicorn" not in " ".join(lines) and "secret" not in " ".join(lines)


# ---------- How many ----------

def quantities(user):
    return {item["name"].split(" (")[0]: item["quantity"] for item in user.cart()["items"]}


@pytest.mark.parametrize("first, second", [
    ("order 10 paneer biryanis for the office", "yes, you choose"), ("das tasty paneer biryani mangwa do", "haan, tum choose karo"),
    ("दस टेस्टी पनीर बिरयानी चाहिए", "हाँ, तुम चुन लो"),
])
def test_a_replacement_dish_keeps_the_quantity(chat, script, first, second):
    seen = script([call("search_restaurants", query="paneer biryani")], "Sorry, there is none. Is a dosa ok?",
                  [call("add_to_cart", dish_id=DISH, quantity=1)], [call("preview_order")])  # the model forgot the 10
    user, say = chat()
    say(first)
    events = say(second)
    assert [item["quantity"] for item in user.cart()["items"]] == [10]
    assert of_type(events, "preview")[0]["preview"]["items"][0]["quantity"] == 10
    assert of_type(events, "tool_start")[0]["args"]["quantity"] == 10  # the screen shows what really happens
    assert "10" in last_result(seen[3]["contents"], "add_to_cart")["note"]


def test_the_quantity_is_used_only_once(chat, script, find_dish):
    other = find_dish(f"d.restaurant_id = (SELECT restaurant_id FROM dishes WHERE id = '{DISH}') AND d.id <> '{DISH}'")
    script([call("add_to_cart", dish_id=DISH)], "Added.", [call("add_to_cart", dish_id=other["id"])], "Added.")
    user, say = chat()
    say("10 tasty mysore masala dosas")
    say(f"and {other['name']} too")
    assert sorted(item["quantity"] for item in user.cart()["items"]) == [1, 10]


def test_a_changed_quantity_is_set_and_not_added(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("add_to_cart", dish_id=DISH, quantity=3)], [call("preview_order")])
    user, say = chat()
    say("2 tasty dosas")
    say("make it three")
    assert [item["quantity"] for item in user.cart()["items"]] == [3]


def test_the_same_dish_added_twice_in_one_answer_keeps_the_quantity(chat, script):
    script([call("add_to_cart", dish_id=DISH), call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    user, say = chat()
    say("2 mysore masala dosas")
    assert [item["quantity"] for item in user.cart()["items"]] == [2]


def test_a_swap_in_the_cart_keeps_the_quantity(chat, script, find_dish):
    other = find_dish(f"d.restaurant_id = (SELECT restaurant_id FROM dishes WHERE id = '{DISH}') AND d.id <> '{DISH}'")
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")],
           [call("add_to_cart", dish_id=DISH, quantity=0, mode="set"), call("add_to_cart", dish_id=other["id"])], [call("preview_order")],
           [call("add_to_cart", dish_id=DISH, replace_cart=True)], [call("preview_order")])
    user, say = chat()
    say("4 tasty dosas")
    say("no, something else")
    assert [(item["dish_id"], item["quantity"]) for item in user.cart()["items"]] == [(other["id"], 4)]
    say("no, another dish instead")
    assert [(item["dish_id"], item["quantity"]) for item in user.cart()["items"]] == [(DISH, 4)]


def test_an_unclear_quantity_is_asked_and_nothing_is_added(chat, script):
    seen = script([call("add_to_cart", dish_id=DISH, quantity=2)], "2 or 3?", [call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    user, say = chat()
    events = say("2 or 3 dosas")
    assert tool_ends(events) == [("add_to_cart", False)] and user.cart()["items"] == []
    assert "Ask the user how many" in last_result(seen[1]["contents"], "add_to_cart")["error"]
    say("3")
    assert [item["quantity"] for item in user.cart()["items"]] == [3]


def test_a_budget_and_minutes_are_never_the_quantity(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    user, say = chat()
    say("mysore masala dosa under 400 in 60 minutes")
    assert [item["quantity"] for item in user.cart()["items"]] == [1]


def test_an_order_ends_the_quantity(chat, script):
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    user, say = chat()
    say("2 tasty dosas")
    say("yes")
    say("tasty mysore masala dosa again")
    assert [item["quantity"] for item in user.cart()["items"]] == [1]


def test_without_ai_the_quantity_is_kept_too(chat, no_ai):
    no_ai()
    user, say = chat(city="Pune", diet="veg")
    line = next(line for line in reply(say("2 tasty masala dosa please")).split("\n") if line.startswith("- "))
    say(line.removeprefix("- ").split(":")[0])
    assert [item["quantity"] for item in user.cart()["items"]] == [2]


def test_without_ai_an_unclear_quantity_is_asked(chat, no_ai):
    no_ai()
    user, say = chat(city="Pune", diet="veg")
    line = next(line for line in reply(say("2 or 3 masala dosa")).split("\n") if line.startswith("- "))
    answer = reply(say(line.removeprefix("- ").split(":")[0]))
    assert "How many" in answer and user.cart()["items"] == []
    say(answer.split(": ")[1])  # the user copies our example
    assert [item["quantity"] for item in user.cart()["items"]] == [2]


# ---------- A budget that is taken back, and money in the chat ----------

def test_a_budget_that_is_taken_back_is_gone(chat, script):
    seen = script("Which dish?", [call("search_restaurants", query="mysore masala dosa", max_price=200)], [call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    user, say = chat(budget=150)  # the profile has a budget too
    say("सब कुछ 200 के अंदर")
    events = say("budget छोड़ो, जो भी price हो, 2 tasty mysore masala dosa order करो")
    assert last_result(seen[2]["contents"], "search_restaurants")["options"]  # the model still sent 200
    assert of_type(events, "preview")[0]["preview"]["budget_warning"] is None
    assert "NO budget" in seen[1]["system"] and "200" not in seen[1]["system"].split("THIS USER")[1]


def test_a_new_budget_after_that_counts_again(chat, script):
    seen = script("Okay", "Okay", [call("search_restaurants", query="dosa")], "Done")
    user, say = chat()
    for message in ("all under 300", "any price", "under 280, is there a dosa?"):
        say(message)
    assert all(option["price"] <= 280 for option in last_result(seen[3]["contents"], "search_restaurants")["options"])


def test_the_model_cannot_speak_about_charges_unless_the_user_asks(chat, script):
    seen = script("Masala Dosa, ₹286. Delivery is free. It is mild.", "The delivery fee is ₹0.")
    user, say = chat()
    assert reply(say("tell me about the masala dosa")) == "Masala Dosa, ₹286. It is mild."
    assert reply(say("what is the delivery fee?")) == "The delivery fee is ₹0."
    assert "GST" not in seen[0]["system"].split("THIS USER")[1] and "Our data has no GST" in seen[1]["system"]


def test_a_correction_in_one_sentence_gives_the_last_number(chat, script):
    script([call("add_to_cart", dish_id=DISH, quantity=1)], [call("preview_order")])
    user, say = chat()
    say("मेरे लिए एक मैसूर मसाला डोसा, एक नहीं, दो मैसूर मसाला डोसा")
    assert user.cart()["items"][0]["quantity"] == 2


# ---------- A clear message such as "2 masala dosa" ----------

def test_a_clear_dish_is_searched_without_the_model(chat, script):
    user, say = chat(city="Pune")
    seen = script()
    events = say("a masala dosa")
    assert [e["type"] for e in events[:3]] == ["tool_start", "tool_end", "dishes"]
    assert seen == []  # several fit, so our code asks which one, see test_choices.py
    script("Sure")
    assert tool_ends(say("thanks")) == []


def test_the_early_search_keeps_the_allergy_rule(chat, script, database):
    user, say = chat(city="Pune", allergens=["dairy"])
    script("Here")
    events = say("2 masala dosa")
    assert tool_ends(events)[0] == ("search_restaurants", True)
    ids = [dish["dish_id"] for event in of_type(events, "dishes") for dish in event["dishes"]]
    with transaction() as conn:
        bad = conn.execute("SELECT id FROM dishes WHERE id = ANY(%s) AND 'dairy' = ANY(allergens)", (ids,)).fetchall()
    assert bad == []


def test_an_unclear_message_waits_for_the_model(chat, script):  # with a full cart: see test_old_cart.py
    _, say = chat(city="Pune")
    script("Hm")
    assert tool_ends(say("2 masala dosa from Tadka Junction")) == []
