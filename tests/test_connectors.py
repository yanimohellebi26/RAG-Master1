"""Connecteurs internes : import, enregistrement et outils. Aucun appel reseau."""

import asyncio
from pathlib import Path

import pytest

import connectors.discovery  # noqa: F401  -- enregistre les connecteurs
from connectors import ConnectorRegistry, ConnectorStatus, connector_registry
from connectors.discovery import ALL_CONNECTORS
from core.config import CONFIG

EXPECTED = {"gmail", "youtube-transcript", "notion", "google-drive"}


@pytest.fixture
def registry():
    registry = ConnectorRegistry()
    for connector_class in ALL_CONNECTORS:
        registry.register(connector_class)
    registry.configure_all(CONFIG["connectors"])
    return registry


def test_the_four_connectors_are_registered():
    assert {c["id"] for c in connector_registry.list_servers()} == EXPECTED
    assert set(CONFIG["connectors"]) == EXPECTED


def test_every_connector_is_configured_and_describes_its_tools(registry):
    for connector_id in EXPECTED:
        connector = registry.get(connector_id)
        assert connector.status is ConnectorStatus.DISABLED
        assert connector.is_enabled == CONFIG["connectors"][connector_id]["enabled"]
        assert connector.tools()


def test_unknown_tool_is_refused(registry):
    for connector_id in EXPECTED:
        with pytest.raises(NotImplementedError):
            asyncio.run(registry.get(connector_id).execute_tool("inconnu"))


def test_gmail_tools_reach_the_service(registry, monkeypatch):
    from api.services.gmail import gmail_service

    monkeypatch.setattr(gmail_service, "fetch_emails", lambda **kwargs: kwargs)
    result = asyncio.run(registry.get("gmail").execute_tool("read_emails", page_size=5))
    assert result == {"page_size": 5}


def test_api_lists_only_working_connectors():
    from api import create_app

    data = create_app().test_client().get("/api/connectors").get_json()
    assert {c["id"] for c in data["servers"]} == EXPECTED


def test_no_stub_and_no_local_package_hiding_the_sdk():
    root = Path(__file__).resolve().parent.parent
    assert not (root / "mcp" / "__init__.py").exists()
    for path in (root / "connectors").glob("*.py"):
        assert "not yet implemented" not in path.read_text(encoding="utf-8")
