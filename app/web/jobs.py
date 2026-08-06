from __future__ import annotations

import copy
import threading
import traceback
import uuid
from dataclasses import dataclass
from typing import Callable

_LOCK = threading.Lock()
_JOBS: dict[str, "Job"] = {}
_ORDER: list[str] = []


@dataclass
class Job:
    id: str
    label: str
    status: str = "running"          # running | done | error
    message: str = ""
    result: object | None = None
    error: str | None = None


def start_job(label: str, work: Callable[[Callable[[str], None]], object]) -> str:
    """Run `work` on a background thread.

    `work` receives a `progress(message)` callback. Its return value becomes
    `job.result`; any exception is captured as `job.error` (the app must never die
    because a background job failed).
    """
    job = Job(id=uuid.uuid4().hex, label=label)
    with _LOCK:
        _JOBS[job.id] = job
        _ORDER.append(job.id)

    def progress(message: str) -> None:
        with _LOCK:
            job.message = message

    def runner() -> None:
        try:
            result = work(progress)
        except Exception as exc:  # noqa: BLE001 - surfaced to the user, never raised
            with _LOCK:
                job.status = "error"
                job.error = f"{type(exc).__name__}: {exc}"
            traceback.print_exc()
        else:
            with _LOCK:
                job.status = "done"
                job.result = result

    threading.Thread(target=runner, name=f"job-{label}", daemon=True).start()
    return job.id


def get_job(job_id: str) -> Job | None:
    """Returns an immutable-enough snapshot; callers never see a half-written update."""
    with _LOCK:
        job = _JOBS.get(job_id)
        return copy.copy(job) if job is not None else None


def list_jobs() -> list[Job]:
    """Most recent first (snapshots)."""
    with _LOCK:
        return [copy.copy(_JOBS[i]) for i in reversed(_ORDER)]
