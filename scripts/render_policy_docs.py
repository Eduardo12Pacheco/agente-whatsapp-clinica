#!/usr/bin/env python3
"""Render the policy tables embedded in ``docs/POLICY.md`` (S81/D10).

The tables come from :mod:`clinic_whatsapp_agent.domain.policy.describe`, the same
source that feeds ``GET /api/v1/policy``, so the documentation cannot drift from
the executable catalog.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from pathlib import Path

from clinic_whatsapp_agent.domain.policy.describe import (
    approval_rule_rows,
    classification_rows,
    tool_catalog_rows,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "docs" / "POLICY.md"
START = "<!-- POLICY:START -->"
END = "<!-- POLICY:END -->"


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: Iterable[str], rows: Iterable[Iterable[object]]) -> list[str]:
    header = list(headers)
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(value) for value in row) + " |")
    return lines


def render_policy_tables() -> str:
    """Return the generated Markdown block, markers included."""
    lines = [START, "", "## Clasificación de datos", ""]
    lines += _table(
        ("Nivel", "Nombre", "Ejemplos", "Regla"),
        (
            (row["level"], row["name"], row["examples"], row["rule"])
            for row in classification_rows()
        ),
    )
    lines += ["", "## Catálogo de herramientas", ""]
    lines += _table(
        ("Herramienta", "Propósito", "Verificado", "Riesgo", "Aprobación", "Clase máxima"),
        (
            (
                f"`{row['name']}`",
                row["purpose"],
                "sí" if row["requires_verified"] else "no",
                row["risk_es"],
                f"`{row['approval_rule']}`" if row["approval_rule"] else "—",
                row["max_result_class"],
            )
            for row in tool_catalog_rows()
        ),
    )
    lines += ["", "## Reglas de aprobación", ""]
    lines += _table(
        ("Regla", "Descripción"),
        ((f"`{row['rule']}`", row["description"]) for row in approval_rule_rows()),
    )
    lines += ["", END, ""]
    return "\n".join(lines)


def _splice(text: str, block: str) -> str:
    if START not in text or END not in text:
        raise SystemExit(f"{DEFAULT_PATH} is missing the {START} / {END} markers")
    before, _, remainder = text.partition(START)
    _, _, after = remainder.partition(END)
    return f"{before.rstrip()}\n\n{block.strip()}\n\n{after.lstrip(chr(10))}"


def check(path: Path = DEFAULT_PATH) -> bool:
    """Return whether the committed policy tables match the domain catalog."""
    if not path.exists():
        return False
    return _splice(path.read_text(encoding="utf-8"), render_policy_tables()).strip() == (
        path.read_text(encoding="utf-8").strip()
    )


def write(path: Path = DEFAULT_PATH) -> Path:
    """Rewrite only the generated block, preserving the prose around it."""
    text = path.read_text(encoding="utf-8")
    path.write_text(_splice(text, render_policy_tables()), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Update the policy tables.")
    parser.add_argument("--check", action="store_true", help="Fail when the tables drifted.")
    parser.add_argument("--path", type=Path, default=DEFAULT_PATH, help="Target Markdown file.")
    args = parser.parse_args(argv)
    if not args.write and not args.check:
        parser.error("use --write or --check")
    if args.check:
        if check(args.path):
            sys.stdout.write("policy tables are up to date\n")
            return 0
        sys.stderr.write("policy tables are stale; run scripts/render_policy_docs.py --write\n")
        return 1
    write(args.path)
    sys.stdout.write(f"updated {args.path}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
