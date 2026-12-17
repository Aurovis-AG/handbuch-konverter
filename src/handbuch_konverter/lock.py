"""Einfache Schreibsperre im Vault, damit nicht zwei Personen gleichzeitig schreiben."""
from __future__ import annotations

import getpass
import json
import socket
import time
from datetime import datetime, timedelta
from pathlib import Path

from .naming import handbuecher_dir

STALE_AFTER = timedelta(hours=6)


class LockedError(Exception):
    def __init__(self, info: dict):
        self.info = info
        super().__init__(f"Der Vault wird gerade von {info.get('user')} ({info.get('host')}) beschrieben "
                         f"(seit {info.get('started_at')}).")


def _file(vault: Path) -> Path:
    return handbuecher_dir(vault) / ".lock"


def _current(vault: Path) -> dict | None:
    try:
        info = json.loads(_file(vault).read_text(encoding="utf-8"))
        started = datetime.fromisoformat(info["started_at"])
    except (OSError, ValueError, KeyError):
        return None
    return None if datetime.now() - started > STALE_AFTER else info


def acquire(vault: Path, timeout_s: int = 0) -> None:
    deadline = time.monotonic() + timeout_s
    while (info := _current(vault)) is not None:
        if time.monotonic() >= deadline:
            raise LockedError(info)
        time.sleep(2)
    f = _file(vault)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"user": getpass.getuser(), "host": socket.gethostname(),
                             "started_at": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")


def release(vault: Path) -> None:
    _file(vault).unlink(missing_ok=True)
