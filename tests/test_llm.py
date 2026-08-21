"""Unit tests for CLI extraction: JSON validation and the retry ladder, with
subprocess mocked — no real `claude` invocation anywhere in this file."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field

import pytest

import ingest.llm as llm
from ingest.common import ReconciliationError
from ingest.pipeline import ingest_pdf
from tests.conftest import FIXTURES
from tests.fixtures.statements_data import SANTANDER_STATEMENTS, to_extraction_json

JULY = SANTANDER_STATEMENTS[1]
JULY_PDF = str(FIXTURES / JULY["filename"])


def envelope(result: str, *, is_error: bool = False, subtype: str = "success") -> str:
    return json.dumps({"is_error": is_error, "subtype": subtype, "result": result})


@dataclass
class FakeProc:
    returncode: int = 0
    stdout: str = ""
    stderr: str = ""


@dataclass
class FakeSubprocess:
    """Scripted subprocess.run replacement recording every invocation."""

    responses: list[FakeProc]
    calls: list[list[str]] = field(default_factory=list)

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        if not self.responses:
            raise AssertionError("unexpected extra claude invocation")
        return self.responses.pop(0)

    def model_of(self, call_index: int) -> str:
        argv = self.calls[call_index]
        return argv[argv.index("--model") + 1]

    def prompt_of(self, call_index: int) -> str:
        argv = self.calls[call_index]
        return argv[argv.index("-p") + 1]


@pytest.fixture()
def fake_subprocess(monkeypatch: pytest.MonkeyPatch):
    def install(responses: list[FakeProc]) -> FakeSubprocess:
        fake = FakeSubprocess(responses=responses)
        monkeypatch.setattr(llm.subprocess, "run", fake.run)
        monkeypatch.setattr(llm, "cli_available", lambda: True)
        return fake

    return install


def good_json() -> dict:
    return to_extraction_json(JULY)


def off_by(cents_delta: int) -> dict:
    """Ground truth with the first charge shifted, so sums no longer reconcile."""
    data = to_extraction_json(JULY)
    for txn in data["transactions"]:
        if txn["amount"] < 0:
            txn["amount"] = round(txn["amount"] - cents_delta / 100.0, 2)
            break
    return data


# --- parsing helpers ---------------------------------------------------------

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"a": 1}', {"a": 1}),
        ('```json\n{"a": 1}\n```', {"a": 1}),
        ('```\n{"a": 1}\n```', {"a": 1}),
        ('Sure! Here is the JSON:\n{"a": 1}', {"a": 1}),  # salvage path
        ("```json\n[1, 2]\n```", [1, 2]),
    ],
)
def test_load_json_tolerates_fences_and_prose(text: str, expected) -> None:
    assert llm.load_json(text) == expected


def test_load_json_rejects_garbage() -> None:
    with pytest.raises(llm.ExtractionError):
        llm.load_json("no json here at all")


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d.update(bank="bbva"),
        lambda d: d.update(last4="xx"),
        lambda d: d.update(period_start="01/07/2026"),
        lambda d: d.update(printed_totals={"cargos": 1.0}),
        lambda d: d.update(transactions=[]),
        lambda d: d["transactions"][0].update(date="7 de julio"),
        lambda d: d["transactions"][0].update(amount="mucho"),
        lambda d: d["transactions"][0].update(description="  "),
    ],
)
def test_normalize_statement_rejects_bad_shapes(mutation) -> None:
    data = good_json()
    mutation(data)
    with pytest.raises(llm.ExtractionError):
        llm.normalize_statement(data)


def test_reconciliation_validator_exact_and_mismatch() -> None:
    ps = llm.normalize_statement(good_json())
    assert llm.statement_discrepancy(ps) is None

    ps_bad = llm.normalize_statement(off_by(100))
    diff = llm.statement_discrepancy(ps_bad)
    assert diff is not None
    assert "off by" in diff and "$1.00" in diff  # the exact cent difference


# --- retry ladder ------------------------------------------------------------

def test_ladder_haiku_then_haiku_with_diff_then_sonnet(
    db: sqlite3.Connection, fake_subprocess
) -> None:
    fake = fake_subprocess(
        [
            FakeProc(stdout=envelope(json.dumps(off_by(100)))),   # haiku: off by $1
            FakeProc(stdout=envelope(json.dumps(off_by(250)))),   # haiku retry: off by $2.50
            FakeProc(stdout=envelope(json.dumps(good_json()))),   # sonnet: exact
        ]
    )
    statement = llm.extract_statement(db, JULY_PDF)
    assert statement.printed_charges_cents == JULY["expected_retiros_cents"]

    assert [fake.model_of(i) for i in range(3)] == ["haiku", "haiku", "sonnet"]
    # Retries carry the exact discrepancy of the previous attempt.
    assert "off by" in fake.prompt_of(1) and "$1.00" in fake.prompt_of(1)
    assert "off by" in fake.prompt_of(2) and "$2.50" in fake.prompt_of(2)
    # First prompt uses the documented CLI contract.
    argv = fake.calls[0]
    assert argv[0] == "claude" and "--output-format" in argv and "json" in argv
    assert "--allowedTools" in argv and argv[argv.index("--allowedTools") + 1] == "Read"

    # Success is cached under the model that produced it.
    row = db.execute("SELECT model FROM extractions").fetchone()
    assert row["model"] == "sonnet"


def test_ladder_exhausted_refuses_and_logs_diff(
    db: sqlite3.Connection, fake_subprocess
) -> None:
    fake = fake_subprocess(
        [FakeProc(stdout=envelope(json.dumps(off_by(100))))] * 3
    )
    with pytest.raises(ReconciliationError) as exc:
        llm.extract_statement(db, JULY_PDF)
    assert "refusing import" in str(exc.value)
    assert "off by" in str(exc.value)
    assert len(fake.calls) == 3
    assert db.execute("SELECT count(*) c FROM extractions").fetchone()["c"] == 0

    # Through the pipeline the refusal becomes an error result, nothing imported.
    fake_subprocess([FakeProc(stdout=envelope(json.dumps(off_by(100))))] * 3)
    result = ingest_pdf(db, JULY_PDF)
    assert result.status == "error"
    assert "off by" in result.error
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 0


def test_schema_failures_walk_the_same_ladder(
    db: sqlite3.Connection, fake_subprocess
) -> None:
    fake = fake_subprocess(
        [
            FakeProc(stdout=envelope("not json at all")),
            FakeProc(stdout=envelope(json.dumps({"bank": "bbva"}))),
            FakeProc(stdout=envelope(json.dumps(good_json()))),
        ]
    )
    statement = llm.extract_statement(db, JULY_PDF)
    assert len(statement.transactions) == len(JULY["rows"])
    assert fake.model_of(2) == "sonnet"


def test_cli_error_envelope_is_an_extraction_error(
    db: sqlite3.Connection, fake_subprocess
) -> None:
    fake_subprocess(
        [FakeProc(stdout=json.dumps({"is_error": True, "subtype": "error_max_turns"}))] * 3
    )
    with pytest.raises(ReconciliationError) as exc:
        llm.extract_statement(db, JULY_PDF)
    assert "error_max_turns" in str(exc.value)


def test_missing_cli_raises_immediately(
    db: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "cli_available", lambda: False)
    with pytest.raises(llm.CliNotFoundError):
        llm.extract_statement(db, JULY_PDF)


# --- cache -------------------------------------------------------------------

def test_cache_means_no_pdf_is_processed_twice(
    db: sqlite3.Connection, fake_subprocess
) -> None:
    fake = fake_subprocess([FakeProc(stdout=envelope(json.dumps(good_json())))])
    first = llm.extract_statement(db, JULY_PDF)
    second = llm.extract_statement(db, JULY_PDF)  # would raise if it called again
    assert len(fake.calls) == 1
    assert first.printed_charges_cents == second.printed_charges_cents
    assert db.execute("SELECT count(*) c FROM extractions").fetchone()["c"] == 1


# --- email batching ----------------------------------------------------------

def email_entry(i: int) -> dict:
    return {
        "bank": "santander",
        "last4": "4567",
        "date": "2026-08-15",
        "description": f"OXXO SUCURSAL {i}",
        "amount": -100.0 - i,
    }


def test_email_batches_of_twenty_and_per_email_cache(
    db: sqlite3.Connection, fake_subprocess
) -> None:
    items = [(f"sha{i:03d}", f"Compra {i} en OXXO SUCURSAL {i}") for i in range(45)]

    def batch_response(size: int, start: int) -> FakeProc:
        return FakeProc(
            stdout=envelope(json.dumps([email_entry(start + j) for j in range(size)]))
        )

    fake = fake_subprocess(
        [batch_response(20, 0), batch_response(20, 20), batch_response(5, 40)]
    )
    results = llm.extract_emails(db, items)
    assert len(fake.calls) == 3  # 45 emails -> 20 + 20 + 5
    assert len(results) == 45
    assert results["sha007"]["amount_cents"] == -10700
    assert db.execute("SELECT count(*) c FROM extractions").fetchone()["c"] == 45

    # Everything cached: a second pass makes zero CLI calls.
    fake2 = fake_subprocess([])
    again = llm.extract_emails(db, items)
    assert fake2.calls == []
    assert again["sha044"]["description"] == "OXXO SUCURSAL 44"


def test_email_null_entries_and_misaligned_array(
    db: sqlite3.Connection, fake_subprocess
) -> None:
    items = [("shaA", "marketing blast"), ("shaB", "Compra en UBER TRIP")]
    fake = fake_subprocess(
        [
            FakeProc(stdout=envelope(json.dumps([None]))),  # wrong length -> retry
            FakeProc(
                stdout=envelope(
                    json.dumps(
                        [None, {
                            "bank": "amex", "last4": "0005", "date": "2026-08-16",
                            "description": "UBER TRIP CDMX", "amount": -95.5,
                        }]
                    )
                )
            ),
        ]
    )
    results = llm.extract_emails(db, items)
    assert len(fake.calls) == 2
    assert results["shaA"] is None
    assert results["shaB"]["amount_cents"] == -9550
    # Nulls are cached too — no re-extraction of known-irrelevant emails.
    fake_subprocess([])
    assert llm.extract_emails(db, items)["shaA"] is None
