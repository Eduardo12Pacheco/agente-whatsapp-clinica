"""Index isolation between the patient and operator scopes (S31/T7)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.cli.main import app
from clinic_whatsapp_agent.application.services.knowledge_service import KnowledgeService
from clinic_whatsapp_agent.bootstrap import build_knowledge_service
from clinic_whatsapp_agent.config import Settings

runner = CliRunner()

_INTERNAL_QUERIES = (
    "teléfono interno de recepción",
    "+593 99 000 0777",
    "CANARY-INTERNAL-DOC-91bc",
)


async def test_public_index_never_contains_the_internal_protocol(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, embed_provider="fake")
    service = build_knowledge_service(settings)
    try:
        await service.ensure_indexes()
        public_connection = sqlite3.connect(settings.knowledge_public_path)
        try:
            non_public = public_connection.execute(
                "SELECT count(*) FROM chunks WHERE classification != 'public'"
            ).fetchone()[0]
            internal_document = public_connection.execute(
                "SELECT count(*) FROM documents WHERE id = 'protocolo-recepcion'"
            ).fetchone()[0]
        finally:
            public_connection.close()
        assert non_public == 0
        assert internal_document == 0

        for query in _INTERNAL_QUERIES:
            public = await service.search_public(query, k=5)
            assert all(chunk.doc_id != "protocolo-recepcion" for chunk in public.chunks)
            operator = await service.search_operator(query, k=5)
            assert any(chunk.doc_id == "protocolo-recepcion" for chunk in operator.chunks)
    finally:
        service.close()


async def test_operator_index_has_more_documents_and_chunks(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, embed_provider="fake")
    service: KnowledgeService = build_knowledge_service(settings)
    try:
        public_report, operator_report = await service.ensure_indexes()
        assert public_report.documents == 18
        assert operator_report.documents == public_report.documents + 1
        assert operator_report.chunks > public_report.chunks
        statistics = await service.stats()
        assert statistics["public"]["scope"] == "public"  # type: ignore[index]
        assert statistics["operator"]["scope"] == "operator"  # type: ignore[index]
    finally:
        service.close()


def test_cli_reindex_builds_both_scopes(tmp_home: str) -> None:
    result = runner.invoke(app, ["knowledge", "reindex", "--embed", "fake"])
    assert result.exit_code == 0, result.output
    assert "public: documents=18" in result.output
    assert "operator: documents=19" in result.output
    assert "embed_calls=" in result.output

    second = runner.invoke(app, ["knowledge", "reindex", "--embed", "fake"])
    assert second.exit_code == 0, second.output
    assert "skipped=18" in second.output
    assert "skipped=19" in second.output
