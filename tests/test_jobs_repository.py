"""Unit tests for async chat job persistence."""

from pathlib import Path

import pytest

import jarvis.infrastructure.persistence.jobs.repository as jobs_repo


@pytest.fixture
def jobs_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the jobs repository at a temp SQLite file."""
    db = tmp_path / "jobs.db"
    monkeypatch.setattr(jobs_repo, "DB_PATH", str(db))
    monkeypatch.setattr(jobs_repo, "JOBS_DB_PATH", db)
    return db


def test_create_and_complete_job(jobs_db: Path) -> None:
    job = jobs_repo.create_job(
        owner_real_name="Alice",
        thread_id="Alice",
        model_name="GPT_4O_MINI",
    )
    assert job.status == "running"
    assert job.model_name == "GPT_4O_MINI"
    done = jobs_repo.update_job(job.id, status="done", response=["Hello"])
    assert done is not None
    assert done.status == "done"
    assert done.finished_at
    assert done.model_name == "GPT_4O_MINI"
    owned = jobs_repo.get_job_for_owner(job.id, "Alice")
    assert owned is not None
    assert jobs_repo.get_job_for_owner(job.id, "Bob") is None


def test_fail_orphan_running_jobs(jobs_db: Path) -> None:
    running = jobs_repo.create_job(owner_real_name="Alice", thread_id="Alice")
    done = jobs_repo.create_job(owner_real_name="Alice", thread_id="Alice")
    jobs_repo.update_job(done.id, status="done", response=["ok"])

    count = jobs_repo.fail_orphan_running_jobs()
    assert count == 1

    orphan = jobs_repo.get_job(running.id)
    assert orphan is not None
    assert orphan.status == "failed"
    assert orphan.error == "Server restarted before this turn finished."
    assert orphan.finished_at

    kept = jobs_repo.get_job(done.id)
    assert kept is not None
    assert kept.status == "done"


def test_list_jobs_for_owner_filters(jobs_db: Path) -> None:
    a1 = jobs_repo.create_job(owner_real_name="Alice", thread_id="Alice")
    a2 = jobs_repo.create_job(owner_real_name="Alice", thread_id="task:1")
    jobs_repo.create_job(owner_real_name="Bob", thread_id="Bob")
    jobs_repo.update_job(a1.id, status="done", response=["hi"])

    alice_all = jobs_repo.list_jobs_for_owner("Alice")
    assert {j.id for j in alice_all} == {a1.id, a2.id}

    alice_main = jobs_repo.list_jobs_for_owner("Alice", thread_id="Alice")
    assert [j.id for j in alice_main] == [a1.id]

    alice_running = jobs_repo.list_jobs_for_owner("Alice", status="running")
    assert [j.id for j in alice_running] == [a2.id]

    with pytest.raises(ValueError, match="Invalid job status"):
        jobs_repo.list_jobs_for_owner("Alice", status="pending")
