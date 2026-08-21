"""Statement/email extraction via the local Claude Code CLI (`claude -p`).

No SDK, no API key: the only integration point is invoking the `claude` binary
found on PATH — its own credential handling is never read or reused directly.

Every extraction is gated by cent-exact reconciliation against the statement's
printed totals and walks a retry ladder on failure:

  attempt 1: --model haiku
  attempt 2: --model haiku, with the exact discrepancy appended to the prompt
  attempt 3: --model sonnet, with the exact discrepancy appended
  then: refuse the import (ReconciliationError carrying the final diff).

Results are cached in extractions(sha256 PRIMARY KEY, model, json, created_at)
so no PDF or email is ever processed twice within a database.

PDF calls run with --max-turns 3, not 1: reading the PDF is a Read-tool
round-trip (assistant -> tool -> assistant), which structurally cannot finish
in one turn — probed empirically, a 1-turn call dies with error_max_turns
before any result. Email batches embed the text inline (no tool needed) and
keep --max-turns 1.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

from ingest.common import (
    ParsedStatement,
    ParsedTransaction,
    ParseError,
    ReconciliationError,
    bytes_sha256,
    cents,
    file_sha256,
)

log = logging.getLogger("gastos.llm")

CLI = "claude"
MODEL_LADDER = ("haiku", "haiku", "sonnet")
# Real statements run 10-20 pages; the Read tool paginates PDFs (>10 pages
# forces chunked reads), so one extraction can need several tool round-trips.
# A tight cap kills the call mid-read (error_max_turns / stop_reason tool_use).
PDF_MAX_TURNS = 16
EMAIL_MAX_TURNS = 1
PDF_TIMEOUT = 600
EMAIL_TIMEOUT = 300
EMAIL_BATCH_SIZE = 20

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LAST4_RE = re.compile(r"^\d{4}$")

BANK_KIND = {"santander": "debit", "amex": "credit"}


class CliNotFoundError(ParseError):
    pass


class ExtractionError(ParseError):
    pass


def cli_available() -> bool:
    return shutil.which(CLI) is not None


def run_claude(prompt: str, model: str, max_turns: int, timeout: int) -> str:
    """One headless CLI call. Returns the JSON envelope's `result` field."""
    if not cli_available():
        raise CliNotFoundError(
            "claude CLI not found on PATH — install Claude Code to use LLM extraction"
        )
    try:
        proc = subprocess.run(
            [
                CLI,
                "-p",
                prompt,
                "--model",
                model,
                "--output-format",
                "json",
                "--max-turns",
                str(max_turns),
                # Headless sessions cannot show permission prompts; without this
                # pre-approval, reading the statement PDF is denied on machines
                # with default permission settings (observed on macOS).
                "--allowedTools",
                "Read",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise ExtractionError(f"claude call timed out after {timeout}s (model {model})")
    envelope = None
    try:
        envelope = json.loads(proc.stdout)
    except json.JSONDecodeError:
        pass
    if proc.returncode != 0 or not isinstance(envelope, dict):
        detail = ""
        if isinstance(envelope, dict):
            detail = f" subtype={envelope.get('subtype')} turns={envelope.get('num_turns')}"
        raise ExtractionError(
            f"claude exited {proc.returncode} (model {model}, max_turns {max_turns}):"
            f"{detail or ' ' + (proc.stderr or proc.stdout)[:300]}"
        )
    if envelope.get("is_error") or "result" not in envelope:
        raise ExtractionError(
            f"claude error envelope: subtype={envelope.get('subtype')}"
            f" turns={envelope.get('num_turns')} errors={envelope.get('errors')}"
        )
    return envelope["result"]


def strip_fences(text: str) -> str:
    s = text.strip()
    if s.startswith("```"):
        first_newline = s.find("\n")
        s = s[first_newline + 1 :] if first_newline != -1 else ""
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3]
    return s.strip()


def load_json(text: str):
    """Parse model output: strict first, then salvage the outermost JSON value."""
    s = strip_fences(text)
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        for open_ch, close_ch in (("{", "}"), ("[", "]")):
            start, end = s.find(open_ch), s.rfind(close_ch)
            if start != -1 and end > start:
                try:
                    return json.loads(s[start : end + 1])
                except json.JSONDecodeError:
                    continue
        raise ExtractionError(f"model response is not valid JSON: {s[:300]}")


# --- statement PDFs -----------------------------------------------------------

STATEMENT_SCHEMA = (
    '{"bank": "santander"|"amex", "last4": str, "period_start": "YYYY-MM-DD", '
    '"period_end": "YYYY-MM-DD", "printed_totals": {"cargos": float, "abonos": float}, '
    '"transactions": [{"date": "YYYY-MM-DD", "description": str, "amount": float}]}'
)


def pdf_prompt(path: str) -> str:
    return (
        f"Read the PDF at {path} (use your Read tool). It is a Mexican bank statement "
        "(Santander México debit or American Express México credit).\n"
        f"Respond with ONLY this JSON, no prose, no code fences: {STATEMENT_SCHEMA}\n"
        "Rules:\n"
        "- Sign convention: expenses/charges/withdrawals NEGATIVE; deposits, income and "
        "payments received POSITIVE.\n"
        "- printed_totals are the statement's own printed period totals as positive "
        "numbers: cargos = 'Total de retiros' (Santander) or 'Total de cargos' (AMEX); "
        "abonos = 'Total de depósitos' (Santander) or 'Total de pagos y créditos' (AMEX).\n"
        "- Include EVERY transaction row, across all pages and sections; join wrapped "
        "description lines; exclude balance/summary lines.\n"
        "- last4: last 4 digits of the account or card number.\n"
        "- Dates without a year take the year from the statement period."
    )


def retry_suffix(problem: str) -> str:
    return (
        "\n\nA previous attempt failed validation with exactly this problem: "
        f"{problem}\n"
        "Re-read the document carefully and fix it — the transaction list must be "
        "complete and its sums must match the printed totals to the cent."
    )


def normalize_statement(data) -> ParsedStatement:
    """Validate the extraction JSON shape and convert to cents. Raises ExtractionError."""
    if not isinstance(data, dict):
        raise ExtractionError("extraction is not a JSON object")
    bank = data.get("bank")
    if bank not in BANK_KIND:
        raise ExtractionError(f"bank must be santander|amex, got {bank!r}")
    last4 = str(data.get("last4", ""))
    digits = re.sub(r"\D", "", last4)
    if not LAST4_RE.match(digits[-4:] if len(digits) >= 4 else ""):
        raise ExtractionError(f"last4 invalid: {last4!r}")
    period_start, period_end = data.get("period_start"), data.get("period_end")
    for label, value in (("period_start", period_start), ("period_end", period_end)):
        if not isinstance(value, str) or not DATE_RE.match(value):
            raise ExtractionError(f"{label} must be YYYY-MM-DD, got {value!r}")
    totals = data.get("printed_totals")
    if not isinstance(totals, dict) or "cargos" not in totals or "abonos" not in totals:
        raise ExtractionError("printed_totals must have cargos and abonos")
    try:
        printed_cargos = cents(float(totals["cargos"]))
        printed_abonos = cents(float(totals["abonos"]))
    except (TypeError, ValueError):
        raise ExtractionError(f"printed_totals not numeric: {totals!r}")
    if printed_cargos < 0 or printed_abonos < 0:
        raise ExtractionError("printed_totals must be positive numbers")
    rows = data.get("transactions")
    if not isinstance(rows, list) or not rows:
        raise ExtractionError("transactions must be a non-empty list")
    txns: list[ParsedTransaction] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ExtractionError(f"transactions[{i}] is not an object")
        date, description, amount = row.get("date"), row.get("description"), row.get("amount")
        if not isinstance(date, str) or not DATE_RE.match(date):
            raise ExtractionError(f"transactions[{i}].date invalid: {date!r}")
        if not isinstance(description, str) or not description.strip():
            raise ExtractionError(f"transactions[{i}].description empty")
        try:
            amount_cents = cents(float(amount))
        except (TypeError, ValueError):
            raise ExtractionError(f"transactions[{i}].amount not numeric: {amount!r}")
        txns.append(
            ParsedTransaction(
                date=date, description=description.strip(), amount_cents=amount_cents
            )
        )
    return ParsedStatement(
        bank=bank,
        kind=BANK_KIND[bank],
        last4=digits[-4:],
        period_start=period_start,
        period_end=period_end,
        transactions=txns,
        printed_charges_cents=printed_cargos,
        printed_credits_cents=printed_abonos,
    )


def fmt_cents(c: int) -> str:
    sign = "-" if c < 0 else ""
    c = abs(c)
    return f"{sign}${c // 100:,}.{c % 100:02d}"


def statement_discrepancy(ps: ParsedStatement) -> str | None:
    """Cent-exact reconciliation check; returns a precise description on mismatch."""
    problems = []
    neg, pos = ps.sum_negative_cents(), ps.sum_positive_cents()
    if neg != ps.printed_charges_cents:
        problems.append(
            f"sum of negative amounts is {fmt_cents(neg)} but printed cargos is "
            f"{fmt_cents(ps.printed_charges_cents)} (off by {fmt_cents(neg - ps.printed_charges_cents)})"
        )
    if pos != ps.printed_credits_cents:
        problems.append(
            f"sum of positive amounts is {fmt_cents(pos)} but printed abonos is "
            f"{fmt_cents(ps.printed_credits_cents)} (off by {fmt_cents(pos - ps.printed_credits_cents)})"
        )
    return "; ".join(problems) if problems else None


def _cache_get(con: sqlite3.Connection, sha: str):
    row = con.execute(
        "SELECT model, json FROM extractions WHERE sha256=?", (sha,)
    ).fetchone()
    return (row["model"], json.loads(row["json"])) if row else None


def _cache_put(con: sqlite3.Connection, sha: str, model: str, data) -> None:
    con.execute(
        "INSERT OR REPLACE INTO extractions(sha256, model, json) VALUES (?,?,?)",
        (sha, model, json.dumps(data, ensure_ascii=False)),
    )
    con.commit()


def extract_statement(
    con: sqlite3.Connection, path: str | Path, sha256: str | None = None
) -> ParsedStatement:
    """Extract one statement PDF (cache -> retry ladder -> refuse)."""
    path = str(Path(path).resolve())
    sha = sha256 or file_sha256(path)

    cached = _cache_get(con, sha)
    if cached:
        ps = normalize_statement(cached[1])
        ps.reconcile()
        return ps

    base = pdf_prompt(path)
    problem: str | None = None
    for attempt, model in enumerate(MODEL_LADDER, start=1):
        prompt = base if problem is None else base + retry_suffix(problem)
        try:
            data = load_json(run_claude(prompt, model, PDF_MAX_TURNS, PDF_TIMEOUT))
            ps = normalize_statement(data)
        except CliNotFoundError:
            raise
        except ExtractionError as exc:
            problem = str(exc)
            log.warning("extraction attempt %d (%s) failed: %s", attempt, model, problem)
            continue
        diff = statement_discrepancy(ps)
        if diff is None:
            _cache_put(con, sha, model, data)
            return ps
        problem = diff
        log.warning("extraction attempt %d (%s) does not reconcile: %s", attempt, model, diff)

    raise ReconciliationError(
        f"refusing import of {path}: extraction failed after "
        f"{len(MODEL_LADDER)} attempts ({'/'.join(MODEL_LADDER)}) — {problem}"
    )


# --- alert emails -------------------------------------------------------------

EMAIL_SCHEMA = (
    '[{"bank": "santander"|"amex"|null, "last4": str, "date": "YYYY-MM-DD", '
    '"description": str, "amount": float} | null, ...]'
)


def email_prompt(bodies: list[str]) -> str:
    blocks = "\n\n".join(
        f"--- EMAIL {i + 1} ---\n{body.strip()[:4000]}" for i, body in enumerate(bodies)
    )
    return (
        f"Below are {len(bodies)} Mexican bank notification emails (Santander México "
        "and American Express México send one per transaction).\n"
        f"Respond with ONLY a JSON array of exactly {len(bodies)} entries, aligned "
        f"1:1 with the emails in order, no prose, no code fences: {EMAIL_SCHEMA}\n"
        "Rules:\n"
        "- Entry i describes EMAIL i. Use null for an email that is not a single-"
        "transaction notification (marketing, statements-ready, OTP, etc.).\n"
        "- Sign convention: purchases/charges/withdrawals NEGATIVE; deposits and "
        "payments received POSITIVE.\n"
        "- description: the merchant/concept as stated (e.g. 'OXXO CONDESA CDMX', "
        "'PAGO RECIBIDO GRACIAS', 'SPEI RECIBIDO MARIA LOPEZ').\n"
        "- last4: the card/account last 4 digits mentioned in the email.\n\n"
        + blocks
    )


def normalize_email_entry(entry) -> dict | None:
    """Validate one array entry. Returns normalized dict or None. Raises on garbage."""
    if entry is None:
        return None
    if not isinstance(entry, dict):
        raise ExtractionError(f"email entry is not an object: {entry!r}")
    bank = entry.get("bank")
    if bank is None:
        return None
    if bank not in BANK_KIND:
        raise ExtractionError(f"email bank invalid: {bank!r}")
    digits = re.sub(r"\D", "", str(entry.get("last4", "")))
    if len(digits) < 4:
        raise ExtractionError(f"email last4 invalid: {entry.get('last4')!r}")
    date = entry.get("date")
    if not isinstance(date, str) or not DATE_RE.match(date):
        raise ExtractionError(f"email date invalid: {date!r}")
    description = entry.get("description")
    if not isinstance(description, str) or not description.strip():
        raise ExtractionError("email description empty")
    try:
        amount_cents = cents(float(entry.get("amount")))
    except (TypeError, ValueError):
        raise ExtractionError(f"email amount not numeric: {entry.get('amount')!r}")
    return {
        "bank": bank,
        "last4": digits[-4:],
        "date": date,
        "description": description.strip(),
        "amount_cents": amount_cents,
    }


def extract_emails(
    con: sqlite3.Connection, items: list[tuple[str, str]]
) -> dict[str, dict | None]:
    """Extract a set of emails. `items` is [(sha256_of_raw, decoded_body_text)].

    Returns {sha: normalized-dict-or-None}. Cached per email; uncached ones are
    batched up to EMAIL_BATCH_SIZE per CLI call with the same model ladder.
    """
    results: dict[str, dict | None] = {}
    pending: list[tuple[str, str]] = []
    for sha, body in items:
        cached = _cache_get(con, sha)
        if cached:
            results[sha] = normalize_email_entry(cached[1])
        else:
            pending.append((sha, body))

    for start in range(0, len(pending), EMAIL_BATCH_SIZE):
        chunk = pending[start : start + EMAIL_BATCH_SIZE]
        bodies = [body for _, body in chunk]
        base = email_prompt(bodies)
        problem: str | None = None
        parsed: list | None = None
        model_used = MODEL_LADDER[0]
        for attempt, model in enumerate(MODEL_LADDER, start=1):
            prompt = base if problem is None else base + retry_suffix(problem)
            try:
                data = load_json(run_claude(prompt, model, EMAIL_MAX_TURNS, EMAIL_TIMEOUT))
                if not isinstance(data, list) or len(data) != len(chunk):
                    raise ExtractionError(
                        f"expected a JSON array of {len(chunk)} entries, got "
                        f"{type(data).__name__} of {len(data) if isinstance(data, list) else 'n/a'}"
                    )
                normalized = [normalize_email_entry(e) for e in data]
            except CliNotFoundError:
                raise
            except ExtractionError as exc:
                problem = str(exc)
                log.warning("email batch attempt %d (%s) failed: %s", attempt, model, problem)
                continue
            parsed = data
            model_used = model
            for (sha, _), entry, norm in zip(chunk, data, normalized):
                _cache_put(con, sha, model, entry)
                results[sha] = norm
            break
        if parsed is None:
            raise ExtractionError(
                f"email batch extraction failed after {len(MODEL_LADDER)} attempts — {problem}"
            )
    return results


# --- LLM categorization pass --------------------------------------------------

CATEGORIZE_BATCH = 40


def categorize_prompt(merchants: list[str], categories: list[str]) -> str:
    numbered = "\n".join(f"{i + 1}. {m}" for i, m in enumerate(merchants))
    return (
        "These are normalized merchant descriptions from Mexican bank transactions "
        "that no rule could categorize.\n"
        f"Categories (choose from EXACTLY these names): {json.dumps(categories, ensure_ascii=False)}\n"
        f"Respond with ONLY a JSON array of exactly {len(merchants)} entries, aligned 1:1, "
        'no prose, no code fences: [{"pattern": str, "category": str|null}, ...]\n'
        "Rules:\n"
        "- pattern: a short UPPERCASE substring of the given description that identifies "
        "the merchant (e.g. for 'RETIRO CAJERO SANTANDER ATM 4402' use 'RETIRO CAJERO'); "
        "it MUST be a contiguous substring of the description it belongs to.\n"
        "- category: the best-fitting category name from the list, or null if genuinely "
        "unclear. Never invent category names.\n\n"
        + numbered
    )


def llm_categorize_uncategorized(con: sqlite3.Connection) -> dict:
    """Categorize Sin categoría rows via one CLI pass per batch of merchants,
    inserting a category_rules row per resolved merchant, then re-applying rules.
    """
    from ingest.categorize import apply_rules_to_uncategorized, sin_categoria_id

    sid = sin_categoria_id(con)
    merchants = [
        r["description_clean"]
        for r in con.execute(
            "SELECT DISTINCT description_clean FROM transactions"
            " WHERE category_id IS NULL OR category_id=? ORDER BY description_clean",
            (sid,),
        )
    ]
    if not merchants:
        return {"merchants": 0, "rules_created": 0, "rows_categorized": 0}

    categories = {
        r["name"]: r["id"]
        for r in con.execute("SELECT id, name FROM categories WHERE name != 'Sin categoría'")
    }
    rules_created = 0
    for start in range(0, len(merchants), CATEGORIZE_BATCH):
        chunk = merchants[start : start + CATEGORIZE_BATCH]
        base = categorize_prompt(chunk, sorted(categories))
        problem: str | None = None
        for attempt, model in enumerate(MODEL_LADDER, start=1):
            prompt = base if problem is None else base + retry_suffix(problem)
            try:
                data = load_json(run_claude(prompt, model, EMAIL_MAX_TURNS, EMAIL_TIMEOUT))
                if not isinstance(data, list) or len(data) != len(chunk):
                    raise ExtractionError(
                        f"expected a JSON array of {len(chunk)} entries"
                    )
            except CliNotFoundError:
                raise
            except ExtractionError as exc:
                problem = str(exc)
                log.warning("categorize attempt %d (%s) failed: %s", attempt, model, problem)
                continue
            for merchant, entry in zip(chunk, data):
                if not isinstance(entry, dict):
                    continue
                category_name = entry.get("category")
                pattern = str(entry.get("pattern") or "").strip().upper()
                if category_name not in categories or not pattern:
                    continue
                if pattern not in merchant:
                    pattern = merchant  # model drifted; fall back to the exact merchant
                exists = con.execute(
                    "SELECT 1 FROM category_rules WHERE pattern=? AND category_id=?",
                    (pattern, categories[category_name]),
                ).fetchone()
                if exists:
                    continue
                con.execute(
                    "INSERT INTO category_rules(pattern, category_id, priority, match_kind)"
                    " VALUES (?,?,?,?)",
                    (pattern, categories[category_name], 70, "contains"),
                )
                rules_created += 1
            break
        else:
            raise ExtractionError(
                f"categorization failed after {len(MODEL_LADDER)} attempts — {problem}"
            )
    con.commit()
    rows = apply_rules_to_uncategorized(con)
    return {"merchants": len(merchants), "rules_created": rules_created, "rows_categorized": rows}
