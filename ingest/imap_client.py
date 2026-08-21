"""Gmail IMAP fetch. STRICTLY read-only: mailbox opened with readonly=True,
messages fetched with BODY.PEEK so not even the \\Seen flag is touched."""
from __future__ import annotations

import imaplib

IMAP_HOST = "imap.gmail.com"


class ImapFetcher:
    """fetch(domains, last_uid) over one authenticated connection per call."""

    def __init__(self, user: str, password: str, label: str = "INBOX") -> None:
        self.user = user
        self.password = password
        self.label = label

    def __call__(self, domains: tuple[str, ...], last_uid: int) -> list[tuple[int, bytes]]:
        with imaplib.IMAP4_SSL(IMAP_HOST) as imap:
            imap.login(self.user, self.password)
            status, _ = imap.select(self.label, readonly=True)
            if status != "OK":
                raise RuntimeError(f"IMAP select {self.label!r} failed: {status}")

            uids: set[int] = set()
            for domain in domains:
                status, data = imap.uid(
                    "SEARCH", None, f"UID {last_uid + 1}:*", "FROM", f'"{domain}"'
                )
                if status != "OK":
                    continue
                for token in (data[0] or b"").split():
                    uid = int(token)
                    # Gmail returns the last message for "N:*" even when N is
                    # beyond it — filter strictly above the cursor.
                    if uid > last_uid:
                        uids.add(uid)

            messages: list[tuple[int, bytes]] = []
            for uid in sorted(uids):
                status, data = imap.uid("FETCH", str(uid), "(BODY.PEEK[])")
                if status == "OK" and data and data[0]:
                    messages.append((uid, data[0][1]))
            return messages
