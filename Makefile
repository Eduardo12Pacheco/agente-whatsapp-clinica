.PHONY: help sync check lint format types arch test coverage lock clean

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
	@echo "  clean     Remove local caches built by the tools"

sync:
	uv sync --group dev --extra openai

check: lint types arch lock test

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

coverage:
	uv run pytest -m "not e2e and not docker and not voice" --cov=clinic_whatsapp_agent --cov-report=term-missing -q

lock:
	uv lock --check

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis htmlcov .coverage
