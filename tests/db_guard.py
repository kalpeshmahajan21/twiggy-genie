"""The tests delete tables, so they may only ever run on a test database."""
from psycopg.conninfo import conninfo_to_dict


def refusal_reason(test_url, real_url):
    """Return why the tests must not run, or None if it is safe."""
    if not test_url:
        return "Set TEST_DATABASE_URL first"
    if test_url == real_url:
        return "TEST_DATABASE_URL must not be the real database"
    if not (conninfo_to_dict(test_url).get("dbname") or "").endswith("_test"):
        return "The test database name must end with _test"
    return None
