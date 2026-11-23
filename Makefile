.PHONY: help sync check lint format types arch test coverage eval lock sidecar ui e2e media clean

help:
	@echo "Targets:"
	@echo "  sync      Install runtime and dev dependencies with uv"
	@echo "  check     Run every quality gate available (lint, format, types, imports, lock, tests)"
	@echo "  lint      Ruff lint and format check"
	@echo "  format    Apply ruff formatting and safe fixes"
	@echo "  types     mypy --strict on src"
	@echo "  arch      import-linter layer contracts"
	@echo "  test      pytest (excluding e2e, docker and voice)"
	@echo "  coverage  pytest with the coverage terminal report"
	@echo "  lock      Verify uv.lock is up to date"
	@echo "  sidecar   Typecheck and test the Node WhatsApp sidecar"
	@echo "  ui        Lint, typecheck, test and API-type drift for the React console"
	@echo "  e2e       Playwright end-to-end suite (requires the built UI)"
	@echo "  media     Regenerate screenshots and the demo GIF from the real UI"
	@echo "  clean     Remove local caches built by the tools"

sync:
	uv sync --group dev --extra openai

check: lint types arch lock test sidecar ui

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

types:
	uv run mypy --strict src

arch:
	uv run lint-imports

test:
	uv run pytest -m "not e2e and not docker and not voice" -q

sidecar:
	PUPPETEER_SKIP_DOWNLOAD=1 npm --prefix sidecar run typecheck
	PUPPETEER_SKIP_DOWNLOAD=1 npm --prefix sidecar test

ui:
	pnpm --dir ui lint
	pnpm --dir ui typecheck
	pnpm --dir ui test
	pnpm --dir ui audit --prod --audit-level high
	pnpm --dir ui gen:api
	git diff --exit-code ui/src/api/schema.d.ts

e2e:
	pnpm --dir ui build
	pnpm --dir ui e2e

media:
	pnpm --dir ui build
	pnpm --dir ui e2e --grep @capture

coverage:
	uv run pytest -m "not e2e and not docker and not voice" --cov=clinic_whatsapp_agent --cov-report=term-missing -q

eval:
	uv run clinic-wa eval --model fake --gate --out evals/reports/fake-latest.json
	uv run clinic-wa eval --write-docs

lock:
	uv lock --check

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis htmlcov .coverage
