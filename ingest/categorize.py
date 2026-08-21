"""Category rule engine: ordered pattern matching over description_clean."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

SIN_CATEGORIA = "Sin categoría"


@dataclass
class Rule:
    id: int
    pattern: str
    category_id: int
    priority: int
    match_kind: str  # 'contains' | 'regex'

    def matches(self, description_clean: str) -> bool:
        if self.match_kind == "contains":
            return self.pattern in description_clean
        try:
            return re.search(self.pattern, description_clean) is not None
        except re.error:
            return False  # a user-authored bad regex must never break ingest


def load_rules(con: sqlite3.Connection) -> list[Rule]:
    return [
        Rule(
            id=row["id"],
            pattern=row["pattern"],
            category_id=row["category_id"],
            priority=row["priority"],
            match_kind=row["match_kind"],
        )
        for row in con.execute(
            "SELECT * FROM category_rules ORDER BY priority, id"
        )
    ]


def sin_categoria_id(con: sqlite3.Connection) -> int:
    return con.execute(
        "SELECT id FROM categories WHERE name=?", (SIN_CATEGORIA,)
    ).fetchone()["id"]


def match_category(rules: list[Rule], description_clean: str) -> int | None:
    for rule in rules:
        if rule.matches(description_clean):
            return rule.category_id
    return None


def categorize(con: sqlite3.Connection, rules: list[Rule], description_clean: str) -> int:
    """Category for a description; unmatched rows land in Sin categoría."""
    return match_category(rules, description_clean) or sin_categoria_id(con)


def backfill(con: sqlite3.Connection) -> int:
    """Categorize every transaction with NULL category. Returns rows updated."""
    rules = load_rules(con)
    fallback = sin_categoria_id(con)
    updated = 0
    for row in con.execute(
        "SELECT id, description_clean FROM transactions WHERE category_id IS NULL"
    ).fetchall():
        category = match_category(rules, row["description_clean"]) or fallback
        con.execute(
            "UPDATE transactions SET category_id=? WHERE id=?", (category, row["id"])
        )
        updated += 1
    con.commit()
    return updated


def apply_rules_to_uncategorized(con: sqlite3.Connection) -> int:
    """Re-run rules over rows still in Sin categoría (or NULL). Never touches
    rows already categorized — manual assignments are preserved."""
    rules = load_rules(con)
    sid = sin_categoria_id(con)
    updated = 0
    for row in con.execute(
        "SELECT id, description_clean FROM transactions"
        " WHERE category_id IS NULL OR category_id = ?",
        (sid,),
    ).fetchall():
        match = match_category(rules, row["description_clean"])
        if match and match != sid:
            con.execute(
                "UPDATE transactions SET category_id=? WHERE id=?", (match, row["id"])
            )
            updated += 1
    con.commit()
    return updated


def main() -> int:
    from api.db import open_db

    con = open_db()
    try:
        print(f"backfilled {backfill(con)} transactions")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
