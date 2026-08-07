"""Update StandardsMap from a terminal, for when the in-app updater can't be
reached because the app won't start. Shared by ./update and update.cmd."""
from __future__ import annotations

from app import platform_util as pu
from app.platform_util import use_utf8_console
from app.updater import apply_update, check_for_update


def main(argv: list[str] | None = None) -> int:
    use_utf8_console()
    print("Checking for updates...")
    status = check_for_update(fetch=True)

    if status.error:
        print(f"! {status.error}")
        return 1
    if status.dirty:
        print("! This copy has local changes, so updating could overwrite them.")
        print("  Commit or discard them first:  git status")
        return 1
    if not status.available:
        print(f"Already up to date (version {status.current}).")
        return 0

    print(f"Updating ({status.behind} new version(s))...")
    try:
        print(apply_update())
    except RuntimeError as exc:
        print(f"! {exc}")
        return 1
    print(f"Start it with {pu.start_command()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
