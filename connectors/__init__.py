"""
Connecteurs internes : YouTube, Notion, Google Drive et Gmail.

Classes Python appelees par l'API Flask (``/api/connectors``), sans rapport avec
le protocole MCP. Le serveur MCP du projet est dans ``mcp_server.py``.
"""

from connectors.base import BaseConnector, ConnectorStatus
from connectors.registry import ConnectorRegistry, connector_registry

__all__ = ["ConnectorRegistry", "connector_registry", "BaseConnector", "ConnectorStatus"]
