"""Unit tests for async chat JobsService (no LLM)."""

from pathlib import Path
from unittest.mock import patch

import pytest

import jarvis.infrastructure.persistence.jobs.repository as jobs_repo
from jarvis.api.services.jobs_service import JobsService


@pytest.fixture
def jobs_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the jobs repository at a temp SQLite file."""
    db = tmp_path / "jobs.db"
    monkeypatch.setattr(jobs_repo, "DB_PATH", str(db))
    monkeypatch.setattr(jobs_repo, "JOBS_DB_PATH", db)
    return db


def test_list_jobs_scopes_to_owner_and_thread(jobs_db: Path) -> None:
    alice = {"real_name": "Alice", "admin": False}
    job = jobs_repo.create_job(owner_real_name="Alice", thread_id="Alice")
    jobs_repo.create_job(owner_real_name="Bob", thread_id="Bob")

    with patch(
        "jarvis.api.services.jobs_service.chat_service._resolve_thread_id",
        return_value="Alice",
    ) as resolve:
        out = JobsService().list_jobs(alice, thread_id="Alice", status="running")

    resolve.assert_called_once_with("Alice", alice, action="read")
    assert len(out) == 1
    assert out[0].job_id == job.id
    assert out[0].status == "running"
    assert out[0].thread_id == "Alice"
    assert out[0].model_name


def test_list_jobs_rejects_bad_status(jobs_db: Path) -> None:
    from fastapi import HTTPException

    alice = {"real_name": "Alice", "admin": False}
    with pytest.raises(HTTPException) as exc_info:
        JobsService().list_jobs(alice, status="nope")
    assert exc_info.value.status_code == 400
    assert "Invalid job status" in str(exc_info.value.detail)
