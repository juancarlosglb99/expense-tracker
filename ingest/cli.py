"""Ingest CLI: `python -m ingest.cli [directory]` (default inbox/pdf).

After importing, a CLI categorization pass runs over rows still in Sin
categoría (creating a category_rules row per resolved merchant). Its failure
never fails the ingest itself.
"""
from __future__ import annotations

import sys

from api.config import inbox_path
from api.db import open_db
from ingest import llm
from ingest.pipeline import ingest_dir


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    directory = args[0] if args else str(inbox_path())

    con = open_db()
    try:
        results = ingest_dir(con, directory)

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

        if any(r.status == "imported" for r in results) and llm.cli_available():
            try:
                stats = llm.llm_categorize_uncategorized(con)
                if stats["merchants"]:
                    print(
                        f"categorize {stats['rows_categorized']} rows via "
                        f"{stats['rules_created']} new rules "
                        f"({stats['merchants']} uncategorized merchants reviewed)"
                    )
            except Exception as exc:  # advisory pass — never fail the ingest
                print(f"categorize pass skipped: {exc}")
    finally:
        con.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
