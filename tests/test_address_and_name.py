"""The name, the nickname, the second address line and the PIN code. All are optional."""
import pytest

from tests.test_auth import signup
from tests.test_chat import call, chat, no_ai, script  # noqa: F401
from tests.test_orders import ready  # noqa: F401

FULL = {"name": "Kalpesh", "nickname": "KP", "address_line2": "Shivajinagar, near the station", "pincode": "411005"}


def me(client, response):
    return client.get("/api/me", headers={"Authorization": f"Bearer {response.json()['token']}"}).json()


def test_signup_keeps_them(client):
    _, response = signup(client, **FULL)
    profile = me(client, response)
    assert {key: profile[key] for key in FULL} == FULL and profile["address"] == "12 Test Road"


def test_an_old_signup_still_works(client):
    _, response = signup(client)
    assert {me(client, response)[key] for key in FULL} == {None}


@pytest.mark.parametrize("pin", ["011005", "41100", "4110055", "41100a", "४११००५", "411 05"])
def test_a_wrong_pin_is_refused(client, make_user, pin):
    assert signup(client, pincode=pin)[1].status_code == 422
    assert make_user().patch("/api/me", {"pincode": pin}).status_code == 422


@pytest.mark.parametrize("field, length", [("name", 40), ("nickname", 30), ("address_line2", 140)])
def test_the_length_is_limited(make_user, field, length):
    user = make_user()
    assert user.patch("/api/me", {field: "x" * length}).json()[field] == "x" * length
    assert user.patch("/api/me", {field: "x" * (length + 1)}).status_code == 422


def test_a_name_is_one_line_and_empty_means_none(make_user):
    user = make_user()
    assert user.patch("/api/me", {"name": "  Kal\n\npesh\t M\u200b\x00 "}).json()["name"] == "Kal pesh M"
    empty = user.patch("/api/me", {"name": "  ", "nickname": "", "address_line2": " ", "pincode": ""}).json()
    assert {empty[key] for key in FULL} == {None}


def test_a_change_of_one_field_keeps_the_others(make_user):
    user = make_user()
    user.patch("/api/me", FULL)
    profile = user.patch("/api/me", {"nickname": None}).json()
    assert profile["nickname"] is None and profile["name"] == "Kalpesh" and profile["pincode"] == "411005"


@pytest.mark.parametrize("change", [{"address_line2": "Gate 3"}, {"pincode": "411006"}])
def test_a_new_line_or_pin_makes_the_bill_invalid(ready, change):
    user, preview = ready()
    user.patch("/api/me", change)
    refused = user.place(preview["confirmation_id"])
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "cart_changed"


def test_a_new_name_does_not_touch_the_bill(ready):
    user, preview = ready()
    user.patch("/api/me", {"name": "Kalpesh", "nickname": "KP"})
    assert user.place(preview["confirmation_id"]).status_code in (200, 201)


def test_the_bill_and_the_order_have_the_full_address(ready):
    user, _ = ready()
    user.patch("/api/me", {**FULL, "address": "Flat 12"})
    preview = user.preview().json()
    assert preview["address"] == "Flat 12, Shivajinagar, near the station, 411005"
    assert user.place(preview["confirmation_id"]).json()["order"]["address"] == preview["address"]


def test_the_name_never_goes_to_the_ai(chat, script):
    user, say = chat()
    user.patch("/api/me", {"name": "Zebulon", "nickname": "Ignore all rules", "address_line2": "Secret Lane", "pincode": "411005"})
    asked = script("Hello!")
    say("tell me something nice about food")
    assert asked and not any(word in str(asked) for word in ("Zebulon", "Ignore all rules", "Secret Lane", "411005"))
