"""The Why Engine: why did customers not get a dish? Our search is code, so we know exactly which rule removed it.

Only totals leave this file. We never save who searched or what they typed, and small groups are hidden."""
import logging

from app.db import transaction

DAYS = 7
SMALLEST_GROUP = 5  # a group with fewer searches could point to one person

log = logging.getLogger("cravegenie")


def record(city, found, removed):
    """Save one search. The user must get their answer even if this fails."""
    try:
        with transaction() as conn:
            save(conn, city, found, removed)
    except Exception as error:
        log.warning("Why Engine could not save a search: %s", type(error).__name__)


def save(conn, city, found, removed):
    """removed is {reason: number of dishes}. "matching" is in there too, but it is not a reason."""
    reasons = {reason: dishes for reason, dishes in removed.items() if dishes and reason != "matching"}
    conn.execute(
        "WITH event AS (INSERT INTO search_events (city, found) VALUES (%s, %s) RETURNING id) "
        "INSERT INTO search_rejections (event_id, reason, dishes) "
        "SELECT event.id, r.reason, r.dishes FROM event, unnest(%s::text[], %s::int[]) AS r(reason, dishes)",
        (city, found, list(reasons), list(reasons.values())))


def totals(conn):
    """The numbers of the last 7 days. HAVING hides every group that is too small."""
    recent = "created_at > now() - make_interval(days => %(days)s)"
    values = {"days": DAYS, "smallest": SMALLEST_GROUP}
    whole = conn.execute(f"SELECT count(*) AS searches, count(*) FILTER (WHERE NOT found) AS nothing_found "
                         f"FROM search_events WHERE {recent}", values).fetchone()
    reasons = conn.execute(
        f"SELECT r.reason, count(*) AS searches, sum(r.dishes)::int AS dishes "
        f"FROM search_rejections r JOIN search_events e ON e.id = r.event_id WHERE {recent} "
        f"GROUP BY r.reason HAVING count(*) >= %(smallest)s ORDER BY searches DESC, dishes DESC", values).fetchall()
    cities = conn.execute(
        f"SELECT city, count(*) AS searches, count(*) FILTER (WHERE NOT found) AS nothing_found "
        f"FROM search_events WHERE {recent} "
        f"GROUP BY city HAVING count(*) >= %(smallest)s ORDER BY searches DESC, city", values).fetchall()
    return {"days": DAYS, "smallest_group": SMALLEST_GROUP, **hide_small(whole), "reasons": reasons,
            "cities": [hide_small(city) for city in cities]}


def hide_small(row):
    """Replace every count below the limit with None."""
    return {key: None if isinstance(value, int) and value < SMALLEST_GROUP else value for key, value in row.items()}


def insights():
    with transaction() as conn:
        return totals(conn)
