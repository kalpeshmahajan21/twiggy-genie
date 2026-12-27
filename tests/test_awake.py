"""The free server sleeps after 15 quiet minutes. A small job on GitHub calls it, so that a first request rarely has to wait."""
from pathlib import Path

JOB = Path(__file__).parent.parent / ".github" / "workflows" / "awake.yml"


def test_the_job_calls_health_every_5_minutes():
    job = JOB.read_text(encoding="utf-8")
    assert 'cron: "*/5 * * * *"' in job and "workflow_dispatch:" in job
    assert "https://cravegenie-api.onrender.com/health" in job  # never the database, see test_health
    assert "--max-time 60" in job and "--retry 2" in job  # 3 tries
    assert "secrets." not in job
