# Gastos — Log

One line per completed task: timestamp | task | verification command | result.
- 2026-08-21T16:18:33Z | task 1 scaffold | `make -n test && ls -d inbox/pdf data migrations api ingest web tests/fixtures` | OK (Makefile parses, all folders+files present)
- 2026-08-21T16:20:25Z | task 2 python env + FastAPI hello + migrations | `make test` | OK (4 passed: schema, idempotent migrate, CHECK constraint, /api/health)
- 2026-08-21T16:25:53Z | task 3 santander parser + fixtures | `.venv/bin/pytest tests/test_santander.py -q` | OK (5 passed; June+July reconcile to the cent, multipage + wraps covered)
- 2026-08-21T16:29:09Z | task 4 amex parser + fixtures | `.venv/bin/pytest tests/test_amex.py -q` | OK (5 passed; cent-exact both cycles, mid-section page-break truncation trap covered, signs verified)
