#!/usr/bin/env python3
"""Render the README metrics block from the committed evaluation reports."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from clinic_whatsapp_agent.application.eval.report import load_report, render_metrics_table

START = "<!-- METRICS:START -->"
END = "<!-- METRICS:END -->"
REPORTS = {
    "fake": "fake-latest.json",
    "ollama": "ollama-qwen2.5-7b-instruct.json",
    "openai": "openai-latest.json",
}


def _reports(directory: Path) -> dict[str, dict[str, object]]:
    reports: dict[str, dict[str, object]] = {}
    for mode, name in REPORTS.items():
        path = directory / name
        if path.exists():
            reports[mode] = load_report(path)
    if "fake" not in reports:
        raise SystemExit(f"missing committed fake report in {directory}")
    return reports


def _rendered(readme: str, reports: dict[str, dict[str, object]]) -> str:
    if START not in readme or END not in readme:
        raise SystemExit(f"README is missing the {START} / {END} markers")
    before, _, remainder = readme.partition(START)
    _, _, after = remainder.partition(END)
    table = render_metrics_table(reports)
    return f"{before}{START}\n{table}\n{END}{after}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Update the README block.")
    parser.add_argument("--check", action="store_true", help="Fail when the block drifted.")
    parser.add_argument("--readme", type=Path, default=Path("README.md"))
    parser.add_argument("--reports-dir", type=Path, default=Path("evals/reports"))
    args = parser.parse_args(argv)
    if not args.write and not args.check:
        parser.error("use --write or --check")
    reports = _reports(args.reports_dir)
    current = args.readme.read_text(encoding="utf-8")
    expected = _rendered(current, reports)
    if args.write:
        args.readme.write_text(expected, encoding="utf-8")
        sys.stdout.write(f"README metrics updated from {args.reports_dir}\n")
        return 0
    if current != expected:
        sys.stderr.write("README metrics are stale; run scripts/render_readme_metrics.py --write\n")
        return 1
    sys.stdout.write("README metrics are up to date\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
