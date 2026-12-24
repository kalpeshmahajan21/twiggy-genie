from fastapi.testclient import TestClient

from app.main import app


def test_health_works_without_a_database(monkeypatch):
    # /health must stay up even when no database is configured.
    monkeypatch.delenv("DATABASE_URL", raising=False)

    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
