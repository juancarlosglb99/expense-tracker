PY := .venv/bin/python
UVICORN := .venv/bin/uvicorn
PYTEST := .venv/bin/pytest

.PHONY: setup build dev api web ingest test verify clean

setup: .venv/.stamp web/node_modules/.stamp

.venv/.stamp: requirements.txt
	bash scripts/setup_py.sh
	@touch .venv/.stamp

web/node_modules/.stamp: web/package.json
	cd web && npm install --no-fund --no-audit
	@touch web/node_modules/.stamp

# Production bundle: the API serves web/dist at / (single port 8000).
build: setup
	cd web && npm run build

# Start API (:8000) and hot-reload dashboard (:5173) together (development).
dev: setup
	bash scripts/dev.sh

api: setup
	$(UVICORN) api.main:app --host 127.0.0.1 --port 8000 --reload

web: setup
	cd web && npm run dev

# One-shot ingest of every PDF in inbox/pdf (idempotent).
ingest: .venv/.stamp
	$(PY) -m ingest.cli inbox/pdf

test: .venv/.stamp
	$(PYTEST) -q

# Fresh DB -> migrate -> ingest fixtures -> API up -> curl endpoints -> Playwright smoke -> teardown.
verify: setup
	bash scripts/verify.sh

clean:
	rm -rf .venv web/node_modules .pytest_cache .verify-tmp
