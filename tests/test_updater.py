"""Update checks, exercised against real local git repos — no network involved.

A bare repo on disk stands in for the remote, so these tests prove the actual git
plumbing rather than mocking it away.
"""
import subprocess

import pytest

from app.updater import apply_update, check_for_update


def _run(*args, cwd):
    proc = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True)
    assert proc.returncode == 0, f"{args} failed: {proc.stdout}{proc.stderr}"
    return proc.stdout.strip()


@pytest.fixture
def checkout(tmp_path):
    """A clone whose 'remote' is a bare repo in the same tmp dir."""
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    work = tmp_path / "work"

    _run("git", "init", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    _run("git", "init", "-b", "main", str(seed), cwd=tmp_path)
    for key, value in (("user.email", "t@example.com"), ("user.name", "T")):
        _run("git", "config", key, value, cwd=seed)
    (seed / "README.md").write_text("v1\n")
    _run("git", "add", "-A", cwd=seed)
    _run("git", "commit", "-m", "first", cwd=seed)
    _run("git", "remote", "add", "origin", str(origin), cwd=seed)
    _run("git", "push", "-u", "origin", "main", cwd=seed)

    _run("git", "clone", str(origin), str(work), cwd=tmp_path)
    for key, value in (("user.email", "t@example.com"), ("user.name", "T")):
        _run("git", "config", key, value, cwd=work)
    return {"work": work, "seed": seed, "origin": origin}


def _publish_new_version(paths, text="v2\n", message="second"):
    seed = paths["seed"]
    (seed / "README.md").write_text(text)
    _run("git", "add", "-A", cwd=seed)
    _run("git", "commit", "-m", message, cwd=seed)
    _run("git", "push", "origin", "main", cwd=seed)


def test_up_to_date_checkout_reports_no_update(checkout):
    status = check_for_update(cwd=checkout["work"])
    assert status.is_git_checkout and status.has_remote
    assert status.error is None
    assert status.behind == 0
    assert status.available is False
    assert status.current  # a short sha


def test_detects_a_newer_version_on_the_remote(checkout):
    _publish_new_version(checkout)
    status = check_for_update(cwd=checkout["work"])
    assert status.behind == 1
    assert status.available is True
    assert status.can_update is True


def test_local_edits_block_updating(checkout):
    _publish_new_version(checkout)
    (checkout["work"] / "README.md").write_text("my own edit\n")
    status = check_for_update(cwd=checkout["work"])
    assert status.dirty is True
    assert status.available is True
    assert status.can_update is False, "must not offer to overwrite local work"
    with pytest.raises(RuntimeError, match="local changes"):
        apply_update(cwd=checkout["work"], sync=False)


def test_apply_update_fast_forwards(checkout):
    _publish_new_version(checkout)
    summary = apply_update(cwd=checkout["work"], sync=False)
    assert "Updated 1" in summary
    assert (checkout["work"] / "README.md").read_text() == "v2\n"
    assert check_for_update(cwd=checkout["work"]).available is False


def test_apply_update_when_current_is_a_no_op(checkout):
    assert "up to date" in apply_update(cwd=checkout["work"], sync=False).lower()


def test_non_git_directory_reports_clearly(tmp_path):
    status = check_for_update(cwd=tmp_path)
    assert status.is_git_checkout is False
    assert status.error and "git" in status.error.lower()
    assert status.available is False


def test_git_repo_without_a_remote_reports_clearly(tmp_path):
    repo = tmp_path / "solo"
    repo.mkdir()
    _run("git", "init", "-b", "main", ".", cwd=repo)
    status = check_for_update(cwd=repo)
    assert status.is_git_checkout is True
    assert status.has_remote is False
    assert status.error and "update source" in status.error
