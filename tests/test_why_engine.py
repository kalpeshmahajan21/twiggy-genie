"""The Why Engine: only totals, never a person."""
import pytest

from app import why_engine
from app.db import transaction


@pytest.fixture
def conn(database):
    """An empty log inside a transaction that is undone at the end, so other tests are not disturbed."""
    with transaction() as conn:
        conn.execute("DELETE FROM search_events")
        yield conn
        conn.rollback()


def search(conn, times=1, city="Pune", found=True, days_ago=0, **removed):
    for _ in range(times):
        why_engine.save(conn, city, found, removed)
    if days_ago:
        conn.execute("UPDATE search_events SET created_at = now() - make_interval(days => %s) WHERE city = %s", (days_ago, city))


def by_reason(result):
    return {row["reason"]: (row["searches"], row["dishes"]) for row in result["reasons"]}


def test_counts_searches_and_dishes_for_each_reason(conn):
    search(conn, times=5, price=10, allergen=2)
    search(conn, times=1, price=100, matching=500)
    result = why_engine.totals(conn)
    assert result["searches"] == 6
    assert by_reason(result) == {"price": (6, 150), "allergen": (5, 10)}  # most searches first, and no "matching"
    assert result["reasons"][0]["reason"] == "price"


def test_groups_with_fewer_than_five_searches_are_hidden(conn):
    search(conn, times=5, city="Pune", price=3)
    search(conn, times=4, city="Delhi", allergen=3)
    result = why_engine.totals(conn)
    assert result["searches"] == 9
    assert by_reason(result) == {"price": (5, 15)}
    assert [row["city"] for row in result["cities"]] == ["Pune"]
    assert "Delhi" not in str(result) and "allergen" not in str(result)
    assert result["smallest_group"] == 5


def test_a_small_number_of_empty_searches_is_hidden(conn):
    search(conn, times=6, city="Pune")
    search(conn, times=4, city="Pune", found=False, price=1)
    result = why_engine.totals(conn)
    assert result["nothing_found"] is None
    assert result["cities"][0]["nothing_found"] is None
    search(conn, times=1, city="Pune", found=False, price=1)
    result = why_engine.totals(conn)
    assert result["nothing_found"] == 5
    assert result["cities"] == [{"city": "Pune", "searches": 11, "nothing_found": 5}]


def test_too_few_searches_show_nothing_at_all(conn):
    search(conn, times=4, found=False, price=1)
    assert why_engine.totals(conn) == {"days": 7, "smallest_group": 5, "searches": None, "nothing_found": None,
                                       "reasons": [], "cities": []}


def test_only_the_last_seven_days_count(conn):
    search(conn, times=5, city="Delhi", days_ago=8, price=1)
    search(conn, times=5, city="Pune", price=1)
    assert why_engine.totals(conn)["searches"] == 5


def test_the_tables_cannot_hold_a_person_or_a_message(database):
    with transaction() as conn:
        columns = {row["column_name"] for row in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name IN ('search_events', 'search_rejections')")}
    assert columns == {"id", "created_at", "city", "found", "event_id", "reason", "dishes"}


def test_every_search_is_saved_with_its_reasons(make_user, monkeypatch):
    saved = []
    real = why_engine.save
    monkeypatch.setattr(why_engine, "save", lambda conn, *values: saved.append(values) or real(conn, *values))
    user = make_user(city="Mumbai", diet="veg", allergens=["shellfish"])
    user.search(query="prawn curry")
    city, found, removed = saved[0]
    assert (city, found, removed["diet"], removed["allergen"]) == ("Mumbai", False, 25, 25)
    user.search(query="idli")
    assert saved[1][1] is True


def test_a_search_still_works_when_saving_fails(make_user, monkeypatch):
    def broken(*args):
        raise RuntimeError("the log is broken")
    monkeypatch.setattr(why_engine, "save", broken)
    assert make_user().search(query="dosa")


def test_the_page_needs_no_login_because_it_has_only_totals(client):
    answer = client.get("/api/insights")
    assert answer.status_code == 200
    assert set(answer.json()) == {"days", "smallest_group", "searches", "nothing_found", "reasons", "cities"}
