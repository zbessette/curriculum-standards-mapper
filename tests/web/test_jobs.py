import time

from app.web.jobs import get_job, list_jobs, start_job


def _wait(job_id, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = get_job(job_id)
        if job.status != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish in time")


def test_successful_job_reports_done_and_result():
    job_id = start_job("import", lambda progress: "42 things")
    job = _wait(job_id)
    assert job.status == "done"
    assert job.result == "42 things"
    assert job.error is None
    assert job.label == "import"


def test_failing_job_captures_the_error_message():
    def boom(progress):
        raise RuntimeError("ollama is not running")

    job = _wait(start_job("match", boom))
    assert job.status == "error"
    assert "ollama is not running" in job.error
    assert job.result is None


def test_progress_messages_are_visible_while_running():
    started = []

    def slow(progress):
        progress("step one")
        started.append(True)
        time.sleep(0.1)
        progress("step two")
        return "ok"

    job_id = start_job("ingest", slow)
    while not started:
        time.sleep(0.01)
    assert "step one" in get_job(job_id).message
    job = _wait(job_id)
    assert job.message == "step two"


def test_unknown_job_id_returns_none():
    assert get_job("nope") is None


def test_jobs_are_listed_most_recent_first():
    a = start_job("a", lambda progress: 1)
    b = start_job("b", lambda progress: 2)
    _wait(a); _wait(b)
    ids = [job.id for job in list_jobs()]
    assert ids.index(b) < ids.index(a)
