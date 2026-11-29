"""Documentation consistency, generated blocks and asset checks (S81/S82)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.cli.docs import check_settings_docs
from clinic_whatsapp_agent.application.eval.report import check_docs, load_report
from clinic_whatsapp_agent.domain.policy.describe import (
    approval_rule_rows,
    classification_rows,
    tool_catalog_rows,
)

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
README = ROOT / "README.md"
README_EN = ROOT / "README.en.md"
ADR_DIR = DOCS / "adr"
START_MARKER = "<!-- METRICS:START -->"
END_MARKER = "<!-- METRICS:END -->"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _headings(text: str) -> list[str]:
    return re.findall(r"^#{1,6} .+$", text, flags=re.MULTILINE)


def _relative_links(text: str) -> set[str]:
    links = re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", text)
    relative: set[str] = set()
    for link in links:
        target = link.strip()
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        target = target.split("#", 1)[0].split("?", 1)[0]
        if target:
            relative.add(target)
    return relative


def _run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed local scripts, no shell
        [sys.executable, script, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_readme_is_at_most_170_lines() -> None:
    assert len(_read(README).splitlines()) <= 170


def test_readme_heading_parity_between_languages() -> None:
    spanish = _headings(_read(README))
    english = _headings(_read(README_EN))
    assert len(spanish) == len(english)
    assert [len(line) - len(line.lstrip("#")) for line in spanish] == [
        len(line) - len(line.lstrip("#")) for line in english
    ]


def test_readme_relative_links_resolve_in_both_languages() -> None:
    for readme in (README, README_EN):
        for target in _relative_links(_read(readme)):
            assert (readme.parent / target).exists(), f"{readme.name}: missing {target}"


def test_readme_lists_every_documentation_page() -> None:
    text = _read(README)
    for page in sorted(DOCS.glob("*.md")):
        assert f"docs/{page.name}" in text, f"README does not link {page.name}"
    assert "docs/adr/README.md" in text


def test_every_adr_has_the_four_required_sections() -> None:
    for adr in sorted(ADR_DIR.glob("000[1-9]-*.md")):
        text = _read(adr)
        for section in ("Context", "Decision", "Consequences", "Alternatives considered"):
            assert f"## {section}" in text, f"{adr.name} is missing {section}"


def test_adr_index_lists_every_decision_record() -> None:
    index = _read(ADR_DIR / "README.md")
    for adr in sorted(ADR_DIR.glob("000[1-9]-*.md")):
        assert adr.name in index, f"ADR index does not list {adr.name}"


def test_docs_do_not_contain_placeholders() -> None:
    candidates = [README, README_EN, *sorted(DOCS.glob("*.md")), *sorted(ADR_DIR.glob("*.md"))]
    pattern = re.compile(r"\bTODO\b|\bTBD\b")
    offenders = [path.name for path in candidates if pattern.search(_read(path))]
    assert offenders == []


def test_hero_svgs_are_deterministic_and_self_contained() -> None:
    result = _run("scripts/generate_hero.py", "--check")
    assert result.returncode == 0, result.stderr

    for theme in ("light", "dark"):
        path = DOCS / "assets" / f"hero-{theme}.svg"
        text = _read(path)
        root = ET.fromstring(text)  # noqa: S314 - trusted committed asset
        assert root.tag.endswith("svg")
        assert root.attrib.get("viewBox") == "0 0 1280 320"
        assert "http" not in text.replace("http://www.w3.org/2000/svg", "")
        assert "<image" not in text
        assert "url(" not in text
        assert "font-family" in text


def test_settings_eval_policy_and_metrics_blocks_are_current() -> None:
    assert check_settings_docs(DOCS / "CONFIGURATION.md")

    reports = {"fake": load_report(ROOT / "evals/reports/fake-latest.json")}
    ollama = ROOT / "evals/reports/ollama-qwen2.5-7b-instruct.json"
    if ollama.exists():
        reports["ollama"] = load_report(ollama)
    assert check_docs(DOCS / "EVAL.md", reports)

    policy = _run("scripts/render_policy_docs.py", "--check")
    assert policy.returncode == 0, policy.stderr

    metrics = _run("scripts/render_readme_metrics.py", "--check")
    assert metrics.returncode == 0, metrics.stderr


def test_policy_tables_are_rendered_from_the_domain_catalog() -> None:
    text = _read(DOCS / "POLICY.md")
    blob = text.split("<!-- POLICY:START -->", 1)[1].split("<!-- POLICY:END -->", 1)[0]
    for row in tool_catalog_rows():
        assert row["name"] in blob
    for row in approval_rule_rows():
        assert row["rule"] in blob
    for row in classification_rows():
        assert f"| {row['level']} |" in blob


def test_third_party_notices_are_current_and_cover_assets() -> None:
    if not (ROOT / "ui" / "node_modules").is_dir() or shutil.which("pnpm") is None:
        pytest.skip("ui/node_modules or pnpm missing")
    result = _run("scripts/generate_third_party.py", "--check")
    assert result.returncode == 0, result.stderr

    text = _read(DOCS / "THIRD_PARTY.md")
    for required in (
        "qwen2.5:7b-instruct",
        "bge-m3",
        "faster-whisper-small",
        "Inter",
        "JetBrains Mono",
        "Chromium",
        "PyInstaller",
        "FFmpeg",
        "MIT",
        "Apache-2.0",
        "OFL-1.1",
        "SHA-256",
    ):
        assert required in text
    assert "Eduardo" not in text.replace("Eduardo Pacheco", "")


def test_architecture_traceability_covers_every_spec_once() -> None:
    text = _read(DOCS / "ARCHITECTURE.md")
    table = text.split("## Trazabilidad", 1)[1]
    rows = re.findall(r"^\| (S\d{1,2}) \|", table, flags=re.MULTILINE)
    assert len(rows) == 84
    assert sorted(rows, key=lambda value: int(value[1:])) == [f"S{i}" for i in range(1, 85)]


def test_architecture_has_the_planned_sections() -> None:
    text = _read(DOCS / "ARCHITECTURE.md")
    for heading in (
        "## Estructura de módulos",
        "## Puertos",
        "## Esquema de estado",
        "## Nodos y aristas",
        "## Esquema de base de datos",
        "## API REST",
        "## Secuencia de aprobación",
        "## Patrones usados",
        "## Trazabilidad",
    ):
        assert heading in text


def test_readme_keeps_the_source_install_and_drops_pre_release_caveats() -> None:
    """v0.1.0 is published: no stale 'pending' notes, the source install stays documented."""
    spanish = _read(README)
    english = _read(README_EN)
    assert "no está publicado" not in spanish
    assert "not published" not in english
    for text in (spanish, english):
        assert "git clone" in text
        assert "uv sync --group dev --extra openai" in text
        assert "clinic-wa serve --demo --fake" in text
        source = next(line for line in text.splitlines() if "git clone" in line)
        assert "cd agente-whatsapp-clinica" in source
        assert source.count(" && ") <= 3


def test_readme_states_the_ci_built_bundles() -> None:
    spanish = _read(README)
    english = _read(README_EN)
    assert "nunca se compilaron" not in spanish
    assert "never built" not in english
    assert "macOS arm64 y Windows x64 se\n  construyen y prueban en CI" in spanish
    assert "macOS arm64 and Windows x64 bundles\n  are built and tested in CI" in english


def test_changelog_records_0_1_0_as_published() -> None:
    text = _read(ROOT / "CHANGELOG.md")
    assert "not published" not in text
    assert "Published on GitHub Releases" in text


def test_readme_graph_is_the_committed_mermaid() -> None:
    graph = _read(DOCS / "graph.md")
    mermaid = graph.split("```mermaid", 1)[1].split("```", 1)[0].strip()
    assert mermaid in _read(README)


def test_readme_has_no_metrics_outside_the_generated_block() -> None:
    text = _read(README)
    outside = text.split(START_MARKER, 1)[0] + text.split(END_MARKER, 1)[1]
    assert not re.search(r"\d+(?:[.,]\d+)?\s?%", outside)
    assert not re.search(r"p50|p95|fugas|violaciones", outside, flags=re.IGNORECASE)


@pytest.mark.parametrize("asset", ["demo.gif", "screenshots/bandeja-light.png"])
def test_readme_media_assets_exist(asset: str) -> None:
    assert (DOCS / "assets" / asset).is_file()
