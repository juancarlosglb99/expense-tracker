"""Ingest CLI: `python -m ingest.cli [directory]` (default inbox/pdf)."""
from __future__ import annotations

import sys

from api.config import inbox_path
from api.db import open_db
from ingest.pipeline import ingest_dir


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    directory = args[0] if args else str(inbox_path())

    con = open_db()
    try:
        results = ingest_dir(con, directory)
    finally:
        con.close()

    if not results:
        print(f"no PDFs found in {directory}")
        return 0

    failures = 0
    for r in results:
        if r.status == "imported":
            print(
                f"imported   {r.path} [{r.bank}] +{r.inserted} rows"
                + (f", {r.merged_from_email} merged from email" if r.merged_from_email else "")
                + (f", {r.skipped_existing} already present" if r.skipped_existing else "")
            )
        elif r.status == "duplicate":
            print(f"duplicate  {r.path} (statement already imported, no-op)")
        else:
            failures += 1
            print(f"ERROR      {r.path}: {r.error}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
