"""Environment/config helpers. Reads .env (stdlib-only, no python-dotenv)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from .env into os.environ (existing vars win)."""
    env_file = path or ROOT / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv()


def db_path() -> Path:
    raw = os.environ.get("GASTOS_DB", "data/gastos.db")
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


DEFAULT_INBOX = Path.home() / "Documents" / "Gastos" / "inbox"


def inbox_path() -> Path:
    """Statement drop folder. Configurable via GASTOS_INBOX (in .env or the
    environment, ~ expands); defaults to ~/Documents/Gastos/inbox. Created on
    first access so drag-and-drop works with zero setup."""
    raw = os.environ.get("GASTOS_INBOX", "").strip()
    if raw:
        p = Path(raw).expanduser()
        if not p.is_absolute():
            p = ROOT / p
    else:
        p = DEFAULT_INBOX
    p.mkdir(parents=True, exist_ok=True)
    return p


def watcher_enabled() -> bool:
    return os.environ.get("GASTOS_WATCHER", "1") != "0"


def email_poller_enabled() -> bool:
    return os.environ.get("GASTOS_EMAIL", "1") != "0"


def email_poll_interval() -> float:
    return float(os.environ.get("GASTOS_EMAIL_INTERVAL", "60"))


def watch_interval() -> float:
    return float(os.environ.get("GASTOS_WATCH_INTERVAL", "2"))


def gmail_credentials() -> tuple[str, str, str] | None:
    """(user, app_password, label) when both credentials are set, else None."""
    user = os.environ.get("GMAIL_USER", "").strip()
    password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    label = os.environ.get("GMAIL_LABEL", "INBOX").strip() or "INBOX"
    if user and password:
        return user, password, label
    return None
