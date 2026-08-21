"""Background email poller: one sync_cycle per minute when credentials exist."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path

from api.config import gmail_credentials
from api.db import open_db
from api.state import STATE
from ingest.emails import sync_cycle
from ingest.imap_client import ImapFetcher


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EmailPoller(threading.Thread):
    def __init__(self, db_path: Path | str | None = None, interval: float = 60.0) -> None:
        super().__init__(daemon=True, name="email-poller")
        self.db_path = db_path
        self.interval = interval
        self.stop_event = threading.Event()

    def run(self) -> None:
        STATE.update_email(running=True)
        try:
            while not self.stop_event.is_set():
                self.poll_once()
                self.stop_event.wait(self.interval)
        finally:
            STATE.update_email(running=False)

    def poll_once(self) -> None:
        credentials = gmail_credentials()
        if credentials is None:
            STATE.update_email(configured=False, label=None)
            return
        user, password, label = credentials
        STATE.update_email(configured=True, label=label)
        try:
            con = open_db(self.db_path)
            try:
                stats = sync_cycle(con, ImapFetcher(user, password, label))
            finally:
                con.close()
            STATE.update_email(last_sync_at=_now(), last_error=None, last_stats=stats)
        except Exception as exc:
            STATE.update_email(last_error=f"{type(exc).__name__}: {exc}")

    def stop(self, timeout: float = 5.0) -> None:
        self.stop_event.set()
        self.join(timeout=timeout)
