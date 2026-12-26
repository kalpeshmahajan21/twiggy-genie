import os
import socket
import threading
import time

import pytest
import uvicorn
from dotenv import load_dotenv

from tests.db_guard import refusal_reason

load_dotenv()
TEST_URL = os.environ.get("TEST_DATABASE_URL")
problem = refusal_reason(TEST_URL, os.environ.get("DATABASE_URL"))
if problem:
    pytest.exit(problem, returncode=1)
os.environ["DATABASE_URL"] = TEST_URL  # from here on the app uses the test database
# Pretend keys: the tests pass on a computer without any key, and a real key is never used by mistake.
os.environ["GEMINI_API_KEY"] = os.environ["SARVAM_API_KEY"] = "fake"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import close_pool, transaction  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

TABLES = "learned, spending, demo_visitors, login_tries, voice_usage, chat_usage, search_rejections, search_events, chat_messages, chats, order_items, orders, confirmations, cart_items, carts, tokens, users, dishes, restaurants"


@pytest.fixture(scope="session", autouse=True)
def database():
    # KEEP_TEST_TABLES=1 lets several test files run side by side after one fresh start.
    if not os.environ.get("KEEP_TEST_TABLES"):
        with transaction() as conn:
            conn.execute(f"DROP TABLE IF EXISTS {TABLES} CASCADE")
        seed()
    yield
    close_pool()


@pytest.fixture(scope="session")
def client(database):
    return TestClient(app)


@pytest.fixture(scope="session")
def server(database):
    """The real app on a real port, for MCP and chat."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    running = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=running.run)
    thread.start()
    while not running.started:
        assert thread.is_alive(), "the server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    running.should_exit = True
    thread.join()


class User:
    """A fresh test user with short helpers for calling the API."""

    def __init__(self, client, **profile):
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", **profile}
        response = client.post("/api/eval/token", json=body)
        assert response.status_code == 200, response.text
        self.client = client
        self.headers = {"Authorization": f"Bearer {response.json()['token']}"}

    def get(self, path, **params):
        return self.client.get(path, params=params, headers=self.headers)

    def post(self, path, headers=None, **body):
        return self.client.post(path, headers={**self.headers, **(headers or {})}, **body)

    def patch(self, path, body):
        return self.client.patch(path, json=body, headers=self.headers)

    def add(self, dish_id, **body):
        return self.client.post("/api/cart/items", json={"dish_id": dish_id, **body}, headers=self.headers)

    def search(self, **params):
        response = self.get("/api/restaurants", **params)
        assert response.status_code == 200, response.text
        return response.json()["restaurants"]

    def cart(self):
        return self.get("/api/cart").json()

    def preview(self, **body):
        return self.client.post("/api/orders/preview", json=body, headers=self.headers)

    def place(self, confirmation_id):
        return self.client.post("/api/orders", json={"confirmation_id": confirmation_id}, headers=self.headers)

    def track(self, order_id):
        return self.get(f"/api/orders/{order_id}")

    def cancel(self, order_id):
        return self.client.post(f"/api/orders/{order_id}/cancel", headers=self.headers)


@pytest.fixture
def make_user(client):
    return lambda **profile: User(client, **profile)


@pytest.fixture
def find_dish(database):
    """Find one real dish in an open Bengaluru restaurant using an SQL condition."""
    def find(condition, city="Bengaluru", is_open=True):
        with transaction() as conn:
            dish = conn.execute(
                "SELECT d.*, r.cuisine FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                f"WHERE r.city = %s AND r.is_open = %s AND ({condition}) ORDER BY d.id LIMIT 1",
                (city, is_open),
            ).fetchone()
        assert dish, f"no dish matches: {condition}"
        return dish
    return find


def error_code(response):
    return response.json()["error"]["code"]
