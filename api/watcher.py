"""Inbox watcher: polls inbox/pdf and auto-ingests new statements.

Stdlib-only polling (no watchdog dependency): every `interval` seconds the
folder is scanned; a file is ingested only after two consecutive scans see the
same size+mtime, so a PDF still being copied is never half-read. Statement
sha256 dedupe makes any double-processing (e.g. upload endpoint + watcher
seeing the same file) a no-op.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path

from api.db import open_db
from api.state import STATE
from ingest.pipeline import ingest_pdf


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class InboxWatcher(threading.Thread):
    def __init__(
        self,
        inbox: Path,
        db_path: Path | str | None = None,
        interval: float = 2.0,
    ) -> None:
        super().__init__(daemon=True, name="inbox-watcher")
        self.inbox = Path(inbox)
        self.db_path = db_path
        self.interval = interval
        self.stop_event = threading.Event()
        # path -> (size, mtime) seen on the previous scan / already ingested
        self._pending: dict[str, tuple[int, float]] = {}
        self._processed: dict[str, tuple[int, float]] = {}

    def run(self) -> None:
        STATE.update_watcher(running=True, inbox=str(self.inbox))
        try:
            while not self.stop_event.is_set():
                try:
                    self.scan_once()
                except Exception as exc:  # never let the loop die
                    STATE.push_watcher_event(
                        {"file": None, "status": "error", "error": str(exc), "at": _now()}
                    )
                self.stop_event.wait(self.interval)
        finally:
            STATE.update_watcher(running=False)

    def scan_once(self) -> None:
        STATE.update_watcher(last_scan_at=_now())
        self.inbox.mkdir(parents=True, exist_ok=True)
        current: dict[str, tuple[int, float]] = {}
        for path in self.inbox.glob("*"):
            if path.suffix.lower() != ".pdf" or not path.is_file():
                continue
            stat = path.stat()
            current[str(path)] = (stat.st_size, stat.st_mtime)

        for path_str, signature in current.items():
            if self._processed.get(path_str) == signature:
                continue
            if self._pending.get(path_str) == signature:
                self._ingest(path_str)
                self._processed[path_str] = signature
                self._pending.pop(path_str, None)
            else:
                self._pending[path_str] = signature

        # Forget files that disappeared so a re-drop is picked up again.
        for known in (self._pending, self._processed):
            for gone in [p for p in known if p not in current]:
                known.pop(gone)

    def _ingest(self, path_str: str) -> None:
        con = open_db(self.db_path)
        try:
            result = ingest_pdf(con, path_str)
        finally:
            con.close()
        STATE.push_watcher_event(
            {
                "file": Path(path_str).name,
                "status": result.status,
                "bank": result.bank,
                "inserted": result.inserted,
                "error": result.error,
                "at": _now(),
            }
        )

    def stop(self, timeout: float = 5.0) -> None:
        self.stop_event.set()
        self.join(timeout=timeout)
