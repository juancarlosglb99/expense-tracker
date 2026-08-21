# Gastos — Log

One line per completed task: timestamp | task | verification command | result.
- 2026-08-21T16:18:33Z | task 1 scaffold | `make -n test && ls -d inbox/pdf data migrations api ingest web tests/fixtures` | OK (Makefile parses, all folders+files present)
- 2026-08-21T16:20:25Z | task 2 python env + FastAPI hello + migrations | `make test` | OK (4 passed: schema, idempotent migrate, CHECK constraint, /api/health)
