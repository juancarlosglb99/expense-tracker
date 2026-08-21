"""Thread-safe in-process state shared by API, inbox watcher and email poller."""
from __future__ import annotations

import threading
from typing import Any


class SyncState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.email: dict[str, Any] = {
            "running": False,
            "configured": False,
            "label": None,
            "last_sync_at": None,
            "last_error": None,
        }
        self.watcher: dict[str, Any] = {
            "running": False,
            "inbox": None,
            "last_scan_at": None,
            "recent": [],  # last few ingest outcomes, newest first
        }

    def update_email(self, **kw: Any) -> None:
        with self._lock:
            self.email.update(kw)

    def update_watcher(self, **kw: Any) -> None:
        with self._lock:
            self.watcher.update(kw)

    def push_watcher_event(self, event: dict, keep: int = 10) -> None:
        with self._lock:
            self.watcher["recent"] = [event] + self.watcher["recent"][: keep - 1]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {"email": dict(self.email), "watcher": dict(self.watcher)}


STATE = SyncState()
