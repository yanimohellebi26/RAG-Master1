"""
Connector registry -- Enregistrement et gestion centralisee des connecteurs.

Usage:
    from connectors import connector_registry

    connector_registry.register(GmailConnector)
    connector_registry.configure_all(config)

    servers = connector_registry.list_servers()
    gmail = connector_registry.get("gmail")
"""

from __future__ import annotations

import logging
from typing import Any, Type

from connectors.base import BaseConnector, ConnectorStatus

logger = logging.getLogger(__name__)


class ConnectorRegistry:
    """Registre central de tous les connecteurs disponibles."""

    def __init__(self) -> None:
        self._server_classes: dict[str, Type[BaseConnector]] = {}
        self._instances: dict[str, BaseConnector] = {}
        self._global_config: dict[str, Any] = {}

    # -- Enregistrement -----------------------------------------------------

    def register(self, server_class: Type[BaseConnector]) -> None:
        """Enregistrer une classe de connecteur."""
        server_id = server_class.CONNECTOR_ID
        if not server_id:
            raise ValueError(f"CONNECTOR_ID manquant pour {server_class.__name__}")
        if server_id in self._server_classes:
            logger.warning(f"Connector '{server_id}' already registered, overwriting.")
        self._server_classes[server_id] = server_class
        logger.debug(f"Registered Connector: {server_id}")

    # -- Configuration ------------------------------------------------------

    def configure_all(self, connectors_config: dict[str, Any]) -> None:
        """
        Configurer tous les serveurs a partir de la section 'connectors' du config.yaml.

        Attendu: connectors_config = {"gmail": {"enabled": true, ...}, ...}
        """
        self._global_config = connectors_config
        for server_id, server_class in self._server_classes.items():
            server_cfg = connectors_config.get(server_id, {})
            self._instances[server_id] = server_class(config=server_cfg)
            status = "enabled" if server_cfg.get("enabled") else "disabled"
            logger.info(f"Connector {server_id}: {status}")

    # -- Acces aux serveurs -------------------------------------------------

    def get(self, server_id: str) -> BaseConnector | None:
        """Recuperer l'instance d'un serveur par son ID."""
        return self._instances.get(server_id)

    def list_servers(self) -> list[dict[str, Any]]:
        """Liste de tous les serveurs avec leur statut."""
        result = []
        for server_id, server_class in self._server_classes.items():
            instance = self._instances.get(server_id)
            if instance:
                result.append(instance.info.to_dict())
            else:
                result.append({
                    "id": server_id,
                    "name": server_class.CONNECTOR_NAME,
                    "category": server_class.CATEGORY,
                    "description": server_class.DESCRIPTION,
                    "status": ConnectorStatus.DISABLED.value,
                    "tools": [],
                })
        return result

    def list_by_category(self, category: str) -> list[dict[str, Any]]:
        """Filtrer les serveurs par categorie."""
        return [s for s in self.list_servers() if s["category"] == category]

    def get_enabled(self) -> list[BaseConnector]:
        """Retourner uniquement les serveurs actives."""
        return [s for s in self._instances.values() if s.is_enabled]

    def get_connected(self) -> list[BaseConnector]:
        """Retourner uniquement les serveurs connectes."""
        return [s for s in self._instances.values() if s.is_connected]

    # -- Lifecycle ----------------------------------------------------------

    async def connect_enabled(self) -> dict[str, bool]:
        """Connecter tous les serveurs actives. Retourne {id: success}."""
        results = {}
        for server in self.get_enabled():
            success = await server.ensure_connected()
            results[server.CONNECTOR_ID] = success
        return results

    async def disconnect_all(self) -> None:
        """Deconnecter proprement tous les serveurs."""
        for server in self._instances.values():
            if server.is_connected:
                await server.safe_disconnect()

    # -- Stats --------------------------------------------------------------

    @property
    def stats(self) -> dict[str, int]:
        """Statistiques du registre."""
        servers = list(self._instances.values())
        return {
            "total": len(self._server_classes),
            "configured": len(servers),
            "enabled": sum(1 for s in servers if s.is_enabled),
            "connected": sum(1 for s in servers if s.is_connected),
        }


# -- Singleton global -------------------------------------------------------

connector_registry = ConnectorRegistry()
