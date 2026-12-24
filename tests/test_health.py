from app import db


def test_health_never_touches_the_database(client, monkeypatch):
    def fail():
        raise AssertionError("/health used the database")

    monkeypatch.setattr(db, "get_pool", fail)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
