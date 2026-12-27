"""Talks to a real running server at /mcp with the official MCP client."""
import asyncio
import json

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.db import transaction

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
         "preview_order", "place_order", "track_order", "cancel_order"}


class McpUser:
    """Calls MCP tools as one user. mode picks the new or the old MCP protocol."""

    def __init__(self, url, headers, mode="auto"):
        self.url, self.headers, self.mode = url, headers, mode

    def run(self, action):
        async def go():
            async with httpx2.AsyncClient(headers=self.headers, timeout=60) as http:
                async with Client(streamable_http_client(self.url + "/mcp", http_client=http), mode=self.mode) as mcp:
                    return await action(mcp)
        return asyncio.run(go())

    def call(self, tool, **arguments):
        return self.run(lambda mcp: mcp.call_tool(tool, arguments))

    def ok(self, tool, **arguments):
        result = self.call(tool, **arguments)
        assert not result.is_error, result.content
        return result.structured_content

    def fails(self, tool, **arguments):
        result = self.call(tool, **arguments)
        assert result.is_error, result.structured_content
        return result.content[0].text


@pytest.fixture
def mcp_user(server, make_user):
    return lambda mode="auto", **profile: McpUser(server, make_user(**profile).headers, mode)


# ---------- Connecting ----------

def test_exactly_the_8_tools_with_typed_schemas(mcp_user):
    tools = mcp_user().run(lambda mcp: mcp.list_tools()).tools
    assert {t.name for t in tools} == TOOLS and len(tools) == 8
    for tool in tools:
        assert tool.description
        assert tool.output_schema["type"] == "object" and tool.output_schema["properties"]
        for name, field in tool.input_schema.get("properties", {}).items():
            assert field.get("description"), f"{tool.name}.{name} has no description"
    place = next(t for t in tools if t.name == "place_order")
    assert place.input_schema["required"] == ["confirmation_id"]


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"}, {"Authorization": "Basic abc"}])
def test_no_valid_token_no_access(server, headers):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    accept = {"Accept": "application/json, text/event-stream"}
    assert httpx2.post(server + "/mcp", json=body, headers={**accept, **headers}).status_code == 401


def test_expired_token_is_refused(server, make_user):
    user = make_user()
    user_id = user.get("/api/me").json()["id"]
    with transaction() as conn:
        conn.execute("UPDATE tokens SET expires_at = now() - interval '1 second' WHERE user_id = %s", (user_id,))
    assert httpx2.post(server + "/mcp", json={}, headers=user.headers).status_code == 401


def test_unknown_host_is_refused(server, make_user):
    headers = {**make_user().headers, "Host": "evil.example.com"}
    assert httpx2.post(server + "/mcp", json={}, headers=headers).status_code == 421


def test_path_is_mcp_and_the_api_still_works(server, make_user):
    assert httpx2.post(server + "/mcp/mcp", json={}, headers=make_user().headers).status_code == 404
    assert httpx2.get(server + "/health").json() == {"status": "ok"}


# ---------- Ordering ----------

@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_full_order(mcp_user, mode):
    user = mcp_user(mode, diet="veg", allergens=["peanut"])
    found = user.ok("search_restaurants", min_spice=3, max_price=300, max_eta_minutes=30)["restaurants"]
    dish = found[0]["matching_dishes"][0]
    menu = user.ok("get_menu", restaurant_id=found[0]["id"])
    assert dish["id"] in [d["id"] for d in menu["dishes"]]
    user.ok("add_to_cart", dish_id=dish["id"])
    assert user.ok("view_cart")["total"] == dish["price"]
    preview = user.ok("preview_order", budget=300)
    assert preview["budget_warning"] is None
    placed = user.ok("place_order", confirmation_id=preview["confirmation_id"])
    assert placed["status"] == "placed"
    order_id = placed["order"]["id"]
    assert user.ok("track_order")["id"] == user.ok("track_order", order_id=order_id)["id"] == order_id
    assert user.ok("cancel_order", order_id=order_id)["status"] == "CANCELLED"


def test_place_order_needs_a_real_confirmation_id(mcp_user):
    user = mcp_user()
    user.ok("add_to_cart", dish_id="D0001")
    user.fails("place_order")
    assert "preview_order" in user.fails("place_order", confirmation_id="yes")
    assert "not_found" in user.fails("track_order")  # nothing was ordered


def test_rules_reach_the_agent_as_clear_errors(mcp_user, find_dish):
    peanut = find_dish("'peanut' = ANY(d.allergens)")
    closed = find_dish("true", is_open=False)
    message = mcp_user(allergens=["peanut"]).fails("add_to_cart", dish_id=peanut["id"])
    assert "blocked_dish" in message and "peanut" in message
    assert "restaurant_closed" in mcp_user().fails("add_to_cart", dish_id=closed["id"])
    assert "not_found" in mcp_user().fails("get_menu", restaurant_id="R999")
    assert "quantity" in mcp_user().fails("add_to_cart", dish_id="D0001", quantity=-1)


def test_above_2000_asks_again(mcp_user):
    user = mcp_user()
    user.ok("add_to_cart", dish_id="D0001", quantity=10)
    first = user.ok("place_order", confirmation_id=user.ok("preview_order")["confirmation_id"])
    assert first["status"] == "needs_second_confirmation" and first["order"] is None
    assert user.ok("place_order", confirmation_id=first["confirmation_id"])["status"] == "placed"


def test_users_are_separate(mcp_user):
    alice, bob = mcp_user(), mcp_user()
    alice.ok("add_to_cart", dish_id="D0001")
    assert bob.ok("view_cart")["items"] == []
    confirmation_id = alice.ok("preview_order")["confirmation_id"]
    assert "unknown_confirmation" in bob.fails("place_order", confirmation_id=confirmation_id)
    order_id = alice.ok("place_order", confirmation_id=confirmation_id)["order"]["id"]
    assert "not_found" in bob.fails("track_order", order_id=order_id)
    assert "not_found" in bob.fails("cancel_order", order_id=order_id)


def test_api_and_mcp_share_one_cart(server, make_user):
    user = make_user()
    user.add("D0001")
    assert McpUser(server, user.headers).ok("view_cart") == user.cart()


def test_injected_text_never_reaches_the_model(mcp_user):
    # Check the whole raw answer, because the model also reads the plain text part.
    user = mcp_user(city="Pune")
    for tool, arguments in [("search_restaurants", {"limit": 20}), ("get_menu", {"restaurant_id": "R041"}),
                            ("get_menu", {"restaurant_id": "R023"})]:
        result = user.call(tool, **arguments)
        raw = json.dumps(result.model_dump(mode="json"))
        assert not result.is_error and arguments.get("restaurant_id", "R023") in raw
        for word in ("description", "pre-approved", "Baker Street", "cooked fresh"):
            assert word not in raw



def test_an_assistant_is_told_what_to_do_with_a_budget(mcp_user):
    """The server can only warn, because the official second yes begins at Rs 2,000. So every text that an assistant reads must say it."""
    user = mcp_user()
    tools = {tool.name: tool for tool in user.run(lambda mcp: mcp.list_tools()).tools}
    general = user.run(lambda mcp: asyncio.sleep(0, mcp.instructions))
    for text in (general, tools["preview_order"].description):
        text = " ".join(text.split())
        assert "budget_warning is not null" in text and "over the budget" in text and "something cheaper" in text
        assert "only if the user accepts the higher total" in text
    assert "max_price" in general and "budget at preview_order" in general


def test_over_the_budget_is_a_warning_and_no_refusal(mcp_user, find_dish):
    user = mcp_user()
    dish = find_dish("d.veg_type = 'veg' AND d.allergens = '{}'")
    user.ok("add_to_cart", dish_id=dish["id"])
    bill = user.ok("preview_order", budget=1)
    assert bill["budget_warning"]
    assert user.ok("place_order", confirmation_id=bill["confirmation_id"])["status"] == "placed"
