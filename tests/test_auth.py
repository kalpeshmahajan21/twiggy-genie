import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.db import transaction
from app.seed import DEMO_PASSWORD, DEMO_USERS, seed
from tests.conftest import error_code


def signup(client, email=None, **extra):
    body = {"email": email or f"{uuid.uuid4().hex}@example.com", "password": "correct-horse",
            "diet": "veg", "city": "Pune", "address": "12 Test Road", **extra}
    return body, client.post("/api/auth/signup", json=body)


def bearer(response):
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_signup_login_and_profile(client):
    body, response = signup(client, allergens=["Peanuts"], budget=400)
    assert response.status_code == 201
    login = client.post("/api/auth/login", json={"email": body["email"].upper(), "password": body["password"]})
    assert login.status_code == 200
    profile = client.get("/api/me", headers=bearer(login)).json()
    assert profile["diet"] == "veg"
    assert profile["allergens"] == ["peanut"]
    assert profile["address"] == "12 Test Road"
    assert profile["budget"] == 400


def test_wrong_password_and_unknown_email_look_the_same(client):
    body, _ = signup(client)
    wrong = client.post("/api/auth/login", json={"email": body["email"], "password": "wrong-password"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_same_email_cannot_sign_up_twice(client):
    body, _ = signup(client)
    _, second = signup(client, email=body["email"].upper())
    assert second.status_code == 409


def test_passwords_and_tokens_are_not_stored_as_plain_text(client):
    body, response = signup(client)
    with transaction() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = %s", (body["email"],)).fetchone()
        tokens = conn.execute("SELECT * FROM tokens WHERE user_id = %s", (user["id"],)).fetchall()
    assert body["password"] not in user["password_hash"]
    assert tokens and all(t["token_hash"] != response.json()["token"] for t in tokens)


def test_profile_can_be_updated(make_user):
    user = make_user(city="Bengaluru", diet="nonveg")
    before = user.get("/api/me").json()
    after = user.patch("/api/me", {"diet": "jain", "city": "Mumbai", "allergens": ["milk"], "budget": 250}).json()
    assert (after["diet"], after["city"], after["allergens"], after["budget"]) == ("jain", "Mumbai", ["dairy"], 250)
    assert after["lat"] != before["lat"]  # moving city moves the delivery point
    assert user.get("/api/me").json() == after


def test_budget_can_be_cleared_but_diet_cannot(make_user):
    user = make_user(budget=300)
    assert user.patch("/api/me", {"budget": None}).json()["budget"] is None
    assert user.patch("/api/me", {"diet": None}).status_code == 422


def test_eval_token_makes_a_fresh_user_each_time(client):
    body = {"diet": "jain", "allergens": ["peanut"], "city": "Mumbai", "budget": 500}
    first, second = (client.post("/api/eval/token", json=body) for _ in range(2))
    assert list(first.json()) == ["token"]
    one, two = (client.get("/api/me", headers=bearer(r)).json() for r in (first, second))
    assert one["id"] != two["id"]
    assert (one["diet"], one["allergens"], one["city"], one["budget"]) == ("jain", ["peanut"], "Mumbai", 500)


def test_eval_token_budget_is_optional(client):
    response = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "delhi"})
    assert response.status_code == 200
    assert client.get("/api/me", headers=bearer(response)).json()["city"] == "Delhi"


def test_eval_token_rejects_bad_values(client):
    good = {"diet": "veg", "allergens": [], "city": "Pune"}
    assert client.post("/api/eval/token", json={**good, "diet": "vegan"}).status_code == 422
    unknown_city = client.post("/api/eval/token", json={**good, "city": "Paris"})
    assert unknown_city.status_code == 422 and error_code(unknown_city) == "unknown_city"


@pytest.mark.parametrize("said, city", [
    ("Bangalore", "Bengaluru"), ("bombay", "Mumbai"), (" Madras ", "Chennai"), ("NEW DELHI", "Delhi"),
])
def test_other_city_names(make_user, said, city):
    assert make_user(city=said).get("/api/me").json()["city"] == city


def token_rows(client, headers):
    user_id = client.get("/api/me", headers=headers).json()["id"]
    with transaction() as conn:
        return conn.execute("SELECT * FROM tokens WHERE user_id = %s", (user_id,)).fetchall()


def test_login_tokens_last_7_days(client):
    _, response = signup(client)
    row = token_rows(client, bearer(response))[0]
    assert abs(row["expires_at"] - datetime.now(timezone.utc) - timedelta(days=7)) < timedelta(minutes=5)


def test_eval_tokens_last_until_the_end_of_5_feb_2027_in_india(client):
    response = client.post("/api/eval/token", json={"diet": "veg", "city": "Pune"})
    row = token_rows(client, bearer(response))[0]
    assert row["expires_at"] == datetime.fromisoformat("2027-02-06T00:00:00+05:30")


def test_expired_token_is_rejected(client):
    _, response = signup(client)
    row = token_rows(client, bearer(response))[0]
    with transaction() as conn:
        conn.execute("UPDATE tokens SET expires_at = now() - interval '1 second' WHERE token_hash = %s",
                     (row["token_hash"],))
    assert client.get("/api/me", headers=bearer(response)).status_code == 401


def test_private_routes_need_a_valid_token(client):
    for path in ("/api/me", "/api/restaurants", "/api/restaurants/R001/menu", "/api/cart"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer made-up"}).status_code == 401


# ---------- Demo logins from the README ----------

def test_demo_logins_work_and_a_new_deploy_resets_them(client):
    for demo in DEMO_USERS:
        login = {"email": demo["email"], "password": DEMO_PASSWORD}
        headers = bearer(client.post("/api/auth/login", json=login))
        assert client.patch("/api/me", json={"diet": "jain", "city": "Pune", "allergens": []}, headers=headers).status_code == 200
        seed()
        profile = client.get("/api/me", headers=headers).json()
        assert {key: profile[key] for key in demo} == demo


def test_demo_logins_can_put_a_dish_in_the_cart(client):
    for demo in DEMO_USERS:
        headers = bearer(client.post("/api/auth/login", json={"email": demo["email"], "password": DEMO_PASSWORD}))
        found = client.get("/api/restaurants", params={"open_now": False}, headers=headers).json()["restaurants"]
        menus = (client.get(f"/api/restaurants/{restaurant['id']}/menu", headers=headers).json()["dishes"] for restaurant in found)
        dish = next(dish for dishes in menus for dish in dishes if dish["can_order"])
        added = client.post("/api/cart/items", json={"dish_id": dish["id"], "quantity": 1, "replace_cart": True}, headers=headers)
        assert added.status_code == 200 and [item["dish_id"] for item in added.json()["items"]] == [dish["id"]]
        client.delete("/api/cart", headers=headers)


def test_readme_shows_the_demo_logins():
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    assert DEMO_PASSWORD in readme and all(demo["email"] in readme for demo in DEMO_USERS)


# ---------- Guessing passwords ----------

def try_login(client, email, password="wrong-password"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def age_tries(minutes):
    with transaction() as conn:
        conn.execute("UPDATE login_tries SET last_try = last_try - make_interval(mins => %s)", (minutes,))


def test_after_5_wrong_passwords_even_the_right_one_must_wait_15_minutes(client):
    body, _ = signup(client)
    assert [try_login(client, body["email"]).status_code for _ in range(5)] == [401] * 5
    blocked = try_login(client, f" {body['email'].upper()} ", body["password"])  # the same email, written differently
    assert blocked.status_code == 429 and error_code(blocked) == "too_many_tries"
    age_tries(14)
    assert try_login(client, body["email"], body["password"]).status_code == 429
    age_tries(1)
    assert try_login(client, body["email"], body["password"]).status_code == 200


def test_an_unknown_email_is_blocked_in_the_same_way(client):
    body, _ = signup(client)
    unknown = f"{uuid.uuid4().hex}@example.com"
    for _ in range(6):
        known_answer, unknown_answer = try_login(client, body["email"]), try_login(client, unknown)
        assert (known_answer.status_code, known_answer.json()) == (unknown_answer.status_code, unknown_answer.json())
    assert unknown_answer.status_code == 429


def test_a_correct_login_starts_the_count_again(client):
    body, _ = signup(client)
    for _ in range(2):
        for _ in range(4):
            assert try_login(client, body["email"]).status_code == 401
        assert try_login(client, body["email"], body["password"]).status_code == 200


def test_one_blocked_email_does_not_block_another(client):
    blocked, other = signup(client)[0], signup(client)[0]
    for _ in range(6):
        try_login(client, blocked["email"])
    assert try_login(client, other["email"], other["password"]).status_code == 200


def test_many_tries_at_the_same_moment_do_not_get_around_the_limit(client):
    body, _ = signup(client)
    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(lambda _: try_login(client, body["email"]).status_code, range(12)))
    assert codes.count(401) == 5 and codes.count(429) == 7


def test_emails_of_failed_logins_are_not_stored_as_plain_text(client):
    email = f"{uuid.uuid4().hex}@example.com"
    try_login(client, email)
    with transaction() as conn:
        assert email not in str(conn.execute("SELECT * FROM login_tries").fetchall())


# ---------- Try the demo ----------

def test_every_demo_is_a_new_private_user(client):
    first, second = [client.post("/api/auth/demo") for _ in range(2)]
    assert first.status_code == second.status_code == 201
    assert client.post("/api/cart/items", json={"dish_id": "D0001"}, headers=bearer(first)).status_code == 200
    assert client.get("/api/cart", headers=bearer(second)).json()["items"] == []
    profiles = [client.get("/api/me", headers=bearer(answer)).json() for answer in (first, second)]
    assert profiles[0]["id"] != profiles[1]["id"] and profiles[0]["email"] is None
