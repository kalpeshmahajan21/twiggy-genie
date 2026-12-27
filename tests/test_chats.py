"""Several chats for one user: each has its own memory, and nobody can read the chats or orders of somebody else."""
import json
from pathlib import Path

import httpx2
import pytest

from app import chat_store
from app.db import transaction
from tests.conftest import error_code
from tests.test_chat import DISH, call, count_orders, of_type, script, tool_ends  # noqa: F401  (script is a fixture)


@pytest.fixture
def talk(server, make_user):
    """Returns (user, say). say(message, chat_id, ...) sends a message to one chat."""
    def make(**profile):
        user = make_user(**profile)

        def say(message, chat_id=None, **more):
            body = {"message": message, "chat_id": chat_id, **more}
            response = httpx2.post(server + "/api/chat", json=body, headers=user.headers, timeout=90)
            assert response.status_code == 200, response.text
            return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        return user, say
    return make


def new_chat(user):
    return user.post("/api/chats").json()["id"]


def words_of(user, chat_id=None):
    return [line["text"] for line in user.get("/api/chat", **({"chat_id": chat_id} if chat_id else {})).json()["messages"]]


def dosa_bill(script, say, chat_id):  # noqa: F811
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    assert of_type(say("order a tasty dosa", chat_id), "preview")


def test_a_new_chat_is_empty_and_the_old_one_is_kept(talk, script):  # noqa: F811
    user, say = talk()
    script("Hello", "Again")
    first = new_chat(user)
    say("tell me a story", first)
    second = new_chat(user)
    assert words_of(user, second) == [] and words_of(user, first) == ["tell me a story", "Hello"]
    say("second talk", second)
    assert [chat["first_words"] for chat in user.get("/api/chats").json()["chats"]] == ["second talk", "tell me a story"]


def test_opening_the_site_again_and_again_makes_no_empty_chats(talk):
    user, _ = talk()
    assert new_chat(user) == new_chat(user)
    assert user.get("/api/chats").json()["chats"] == []


def test_without_a_chat_id_everything_works_as_before(talk, script):  # noqa: F811
    user, say = talk()
    script("One", "Two")
    say("first")
    say("second")
    assert words_of(user) == ["first", "One", "second", "Two"]


def test_a_yes_in_a_new_chat_never_places_the_bill_of_an_old_chat(talk, script):  # noqa: F811
    user, say = talk()
    old = new_chat(user)
    dosa_bill(script, say, old)
    script("Yes to what?")
    events = say("yes", new_chat(user))
    assert ("place_order", True) not in tool_ends(events) and count_orders(user) == 0
    say("haan", old)  # the chat where the bill was shown
    assert count_orders(user) == 1


def test_a_yes_in_an_old_chat_does_not_cover_an_equal_bill_of_a_newer_chat(talk, script):  # noqa: F811
    user, say = talk()
    old = new_chat(user)
    dosa_bill(script, say, old)
    script([call("preview_order")])
    assert of_type(say("show my bill", new_chat(user)), "preview")  # the same total
    script("Which one?")
    say("yes", old)
    assert count_orders(user) == 0


def test_the_model_cannot_place_it_from_a_new_chat_either(talk, script):  # noqa: F811
    user, say = talk()
    dosa_bill(script, say, new_chat(user))
    with transaction() as conn:
        bill = conn.execute("SELECT id FROM confirmations ORDER BY created_at DESC LIMIT 1").fetchone()["id"]
    script([call("place_order", confirmation_id=bill)], "Sorry")
    assert ("place_order", False) in tool_ends(say("yes", new_chat(user))) and count_orders(user) == 0


def test_budget_quantity_and_language_stay_in_their_chat(talk, script):  # noqa: F811
    user, say = talk()
    script("ठीक है")
    old = new_chat(user)
    say("मुझे 250 के अंदर दो डोसा चाहिए", old)
    inside = chat_store.open_chat(user.get("/api/me").json(), old)
    outside = chat_store.open_chat(inside, new_chat(user))
    assert chat_store.budget_from_chat(inside) == 250 and chat_store.budget_from_chat(outside) is None
    assert chat_store.load_wish(inside).quantity_of("Masala Dosa") == 2 and chat_store.load_wish(outside).quantity_of("Masala Dosa") is None
    assert chat_store.language_of_chat(inside) != "English" and chat_store.language_of_chat(outside) == "English"


def test_the_model_sees_only_this_chat(talk, script):  # noqa: F811
    user, say = talk()
    script("Noted")
    say("my secret word is mango", new_chat(user))
    seen = script("Hi")
    say("tell me a story", new_chat(user))
    assert "mango" not in json.dumps(seen[0]["contents"])


def test_an_old_chat_can_be_continued(talk, script):  # noqa: F811
    user, say = talk()
    script("One", "Two", "Three")
    old = new_chat(user)
    say("first", old)
    say("other", new_chat(user))
    say("go on", old)
    assert words_of(user, old) == ["first", "One", "go on", "Three"]


def test_nobody_can_use_the_chat_or_orders_of_another_user(talk, server, script):  # noqa: F811
    owner, say = talk()
    script("Hello")
    chat_id = new_chat(owner)
    say("private words", chat_id)
    thief, _ = talk()
    assert error_code(thief.get("/api/chat", chat_id=chat_id)) == "not_found"
    assert httpx2.post(server + "/api/chat", json={"message": "hi", "chat_id": chat_id}, headers=thief.headers).status_code == 404
    assert thief.client.delete(f"/api/chats/{chat_id}", headers=thief.headers).status_code == 404
    assert thief.get("/api/chats").json()["chats"] == [] and thief.get("/api/orders").json()["orders"] == []
    assert words_of(owner, chat_id) == ["private words", "Hello"]


def test_a_chat_can_be_deleted_and_the_orders_stay(talk, script):  # noqa: F811
    user, say = talk()
    chat_id = new_chat(user)
    dosa_bill(script, say, chat_id)
    say("yes", chat_id)
    assert user.client.delete(f"/api/chats/{chat_id}", headers=user.headers).status_code == 204
    assert error_code(user.get("/api/chat", chat_id=chat_id)) == "not_found"
    order = user.get("/api/orders").json()["orders"][0]
    assert order["status"] == "PLACED" and order["items"][0]["quantity"] == 1 and order["total"] > 0 and order["placed_at"]


def test_order_again_makes_the_same_bill_and_waits_for_a_yes(talk, script):  # noqa: F811
    user, say = talk()
    script([call("add_to_cart", dish_id=DISH, quantity=2)], [call("preview_order")])
    say("order 2 tasty dosas")
    say("yes")
    assert count_orders(user) == 1
    order = user.get("/api/orders").json()["orders"][0]
    seen = script()
    events = say("Order again", new_chat(user), order_id=order["id"])
    bill = of_type(events, "preview")[0]["preview"]
    assert [(item["dish_id"], item["quantity"]) for item in bill["items"]] == [(DISH, 2)] and count_orders(user) == 1 and seen == []


def test_order_again_of_somebody_else_gives_nothing(talk, script):  # noqa: F811
    owner, say = talk()
    dosa_bill(script, say, None)
    say("yes")
    order_id = owner.get("/api/orders").json()["orders"][0]["id"]
    _, steal = talk()
    script("I cannot do that")
    assert of_type(steal("Order again", order_id=order_id), "preview") == []


def test_old_messages_become_one_chat_and_none_is_lost(make_user):
    """The update of the database, on rows from before chats existed. It can also run twice."""
    user = make_user()
    user_id = user.get("/api/me").json()["id"]
    schema = Path("app/schema.sql").read_text(encoding="utf-8")
    with transaction() as conn:
        for role, text in (("user", "old question"), ("model", "old answer")):
            conn.execute("INSERT INTO chat_messages (user_id, role, parts) VALUES (%s, %s, %s)",
                         (user_id, role, chat_store.Jsonb([{"text": text}])))
        conn.execute(schema)
        conn.execute(schema)
        assert conn.execute("SELECT count(*) AS n FROM chat_messages WHERE chat_id IS NULL").fetchone()["n"] == 0
    chats = user.get("/api/chats").json()["chats"]
    assert [chat["first_words"] for chat in chats] == ["old question"] and words_of(user, chats[0]["id"]) == ["old question", "old answer"]
