from tests.db_guard import refusal_reason

TEST = "postgresql://user@host/twiggy_test"
REAL = "postgresql://user@host/neondb"


def test_only_a_separate_test_database_is_accepted():
    assert refusal_reason(TEST, REAL) is None
    assert refusal_reason(REAL, TEST)  # swapped
    assert refusal_reason(TEST, TEST)
    assert refusal_reason(None, REAL)
    assert refusal_reason("postgresql://user@host", REAL)
    assert refusal_reason("postgresql://user@host/twiggy_test_old", REAL)
