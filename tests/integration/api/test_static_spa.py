"""SPA static fallback: built UI served, missing UI returns a clear 503 (D24)."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from clinic_whatsapp_agent.adapters.api.app import create_app

pytestmark = pytest.mark.integration


async def test_static_fallback_serves_index_and_assets(tmp_path: Path) -> None:
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text('<div id="root">consola</div>', encoding="utf-8")
    (static / "theme-init.js").write_text("/* theme */\n", encoding="utf-8")
    (static / "assets" / "app.js").write_text("console.log('ok')\n", encoding="utf-8")
    app = create_app(None, static_dir=static)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        root = await client.get("/")
        assert root.status_code == 200
        assert '<div id="root">consola</div>' in root.text
        deep_link = await client.get("/bandeja/conv_123")
        assert deep_link.status_code == 200
        assert '<div id="root">' in deep_link.text
        theme = await client.get("/theme-init.js")
        assert theme.status_code == 200
        assert "javascript" in theme.headers["content-type"]
        asset = await client.get("/assets/app.js")
        assert asset.status_code == 200
        missing_asset = await client.get("/assets/nope.js")
        assert missing_asset.status_code == 404
        traversal = await client.get("/../pyproject.toml")
        assert traversal.status_code in {404, 200}
        if traversal.status_code == 200:
            assert "project" not in traversal.text


async def test_missing_ui_returns_503_html_and_json(tmp_path: Path) -> None:
    app = create_app(None, static_dir=tmp_path / "nope")
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        html = await client.get("/")
        assert html.status_code == 503
        assert "UI no construida" in html.text
        assert "clinic-wa ui build" in html.text
        payload = await client.get("/", headers={"Accept": "application/json"})
        assert payload.status_code == 503
        assert payload.json()["error"]["code"] == "ui_not_built"
