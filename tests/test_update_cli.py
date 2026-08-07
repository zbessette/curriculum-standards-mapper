"""The terminal updater is the fallback for when the app itself won't start, so
it must never traceback and must never fast-forward over someone's local edits."""
from app import platform_util as pu, update_cli
from app.updater import UpdateStatus


def _status(**kw) -> UpdateStatus:
    return UpdateStatus(is_git_checkout=True, has_remote=True, current="abc1234", **kw)


def test_up_to_date_exits_clean(capsys, monkeypatch):
    monkeypatch.setattr(update_cli, "check_for_update", lambda **kw: _status())
    assert update_cli.main([]) == 0
    assert "Already up to date" in capsys.readouterr().out


def test_a_dirty_checkout_refuses_and_never_calls_apply(capsys, monkeypatch):
    monkeypatch.setattr(update_cli, "check_for_update", lambda **kw: _status(behind=2, dirty=True))
    monkeypatch.setattr(update_cli, "apply_update",
                        lambda **kw: (_ for _ in ()).throw(AssertionError("applied anyway")))
    assert update_cli.main([]) == 1
    assert "local changes" in capsys.readouterr().out


def test_an_unreachable_remote_is_reported_not_raised(capsys, monkeypatch):
    monkeypatch.setattr(update_cli, "check_for_update",
                        lambda **kw: _status(error="Couldn't reach the update server."))
    assert update_cli.main([]) == 1
    out = capsys.readouterr().out
    assert "reach the update server" in out
    assert "Traceback" not in out


def test_a_successful_update_tells_you_how_to_restart(capsys, monkeypatch):
    monkeypatch.setattr(pu, "IS_WINDOWS", True)
    monkeypatch.setattr(update_cli, "check_for_update", lambda **kw: _status(behind=1))
    monkeypatch.setattr(update_cli, "apply_update", lambda: "Updated 1 version(s).")
    assert update_cli.main([]) == 0
    out = capsys.readouterr().out
    assert "Updated 1 version(s)." in out
    assert "run.cmd" in out


def test_a_failed_merge_is_reported_readably(capsys, monkeypatch):
    monkeypatch.setattr(update_cli, "check_for_update", lambda **kw: _status(behind=1))

    def boom():
        raise RuntimeError("Update failed: would overwrite local file")

    monkeypatch.setattr(update_cli, "apply_update", boom)
    assert update_cli.main([]) == 1
    assert "would overwrite local file" in capsys.readouterr().out
