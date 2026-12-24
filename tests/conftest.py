import os

import pytest
from dotenv import load_dotenv

load_dotenv()
TEST_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_URL:
    pytest.exit("Set TEST_DATABASE_URL first", returncode=1)
if TEST_URL == os.environ.get("DATABASE_URL"):
    pytest.exit("TEST_DATABASE_URL must not be the real database", returncode=1)
os.environ["DATABASE_URL"] = TEST_URL  # from here on the app uses the test database

from fastapi.testclient import TestClient  # noqa: E402

from app.db import close_pool, transaction  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

TABLES = "cart_items, carts, tokens, users, dishes, restaurants"


@pytest.fixture(scope="session", autouse=True)
def database():
    with transaction() as conn:
        conn.execute(f"DROP TABLE IF EXISTS {TABLES} CASCADE")
    seed()
    yield
    close_pool()


@pytest.fixture(scope="session")
def client(database):
    return TestClient(app)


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
