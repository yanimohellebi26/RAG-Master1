"""
Base Connecteur -- Classe abstraite pour tous les connecteurs.

Chaque connecteur herite de BaseConnector et implemente :
  - connect()    : etablir la connexion au service
  - disconnect() : fermer la connexion proprement
  - health()     : verifier que le service est accessible
  - tools()      : liste des outils exposes par ce serveur
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class ConnectorStatus(str, Enum):
    """Etat d'un connecteur."""
    DISABLED = "disabled"
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"


@dataclass
class ToolDefinition:
    """Definition d'un outil expose par un connecteur."""
    name: str
    description: str
    parameters: dict[str, Any] = field(default_factory=dict)
    required_params: list[str] = field(default_factory=list)


@dataclass
class ConnectorInfo:
    """Metadonnees d'un connecteur."""
    id: str
    name: str
    category: str
    description: str
    status: ConnectorStatus = ConnectorStatus.DISABLED
    version: str = "0.1.0"
    tools: list[ToolDefinition] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "status": self.status.value,
            "version": self.version,
            "tools": [
                {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                    "required_params": t.required_params,
                }
                for t in self.tools
            ],
        }


class BaseConnector(ABC):
    """
    Classe abstraite pour un connecteur.

    Chaque implementation concrete doit definir :
      - CONNECTOR_ID   : identifiant unique (ex: "gmail", "brave-search")
      - CONNECTOR_NAME : nom affichable (ex: "Gmail", "Brave Search")
      - CATEGORY    : categorie de la checklist
      - DESCRIPTION : description courte

    Et implementer les methodes abstraites.
    """

    CONNECTOR_ID: str = ""
    CONNECTOR_NAME: str = ""
    CATEGORY: str = ""
    DESCRIPTION: str = ""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self._status = ConnectorStatus.DISABLED
        self._tools: list[ToolDefinition] = []
        self.logger = logging.getLogger(f"connectors.{self.CONNECTOR_ID}")

    # -- Proprietes ---------------------------------------------------------

    @property
    def status(self) -> ConnectorStatus:
        return self._status

    @property
    def info(self) -> ConnectorInfo:
        return ConnectorInfo(
            id=self.CONNECTOR_ID,
            name=self.CONNECTOR_NAME,
            category=self.CATEGORY,
            description=self.DESCRIPTION,
            status=self._status,
            tools=self._tools,
        )

    @property
    def is_connected(self) -> bool:
        return self._status == ConnectorStatus.CONNECTED

    @property
    def is_enabled(self) -> bool:
        return self.config.get("enabled", False)

    # -- Methodes abstraites ------------------------------------------------

    @abstractmethod
    async def connect(self) -> bool:
        """Etablir la connexion au service externe. Retourne True si OK."""
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        """Fermer la connexion proprement."""
        ...

    @abstractmethod
    async def health(self) -> bool:
        """Verifier que le service est accessible."""
        ...

    @abstractmethod
    def tools(self) -> list[ToolDefinition]:
        """Retourner la liste des outils exposes par ce serveur."""
        ...

    # -- Methodes utilitaires -----------------------------------------------

    async def ensure_connected(self) -> bool:
        """Se connecter si pas deja connecte."""
        if self.is_connected:
            return True
        if not self.is_enabled:
            self.logger.debug(f"Connector {self.CONNECTOR_ID} is disabled.")
            return False
        self._status = ConnectorStatus.CONNECTING
        try:
            success = await self.connect()
            self._status = ConnectorStatus.CONNECTED if success else ConnectorStatus.ERROR
            return success
        except Exception as exc:
            self.logger.error(f"Connection failed for {self.CONNECTOR_ID}: {exc}")
            self._status = ConnectorStatus.ERROR
            return False

    async def safe_disconnect(self) -> None:
        """Deconnecter en gerant les erreurs."""
        try:
            await self.disconnect()
        except Exception as exc:
            self.logger.warning(f"Error disconnecting {self.CONNECTOR_ID}: {exc}")
        finally:
            self._status = ConnectorStatus.DISCONNECTED

    async def execute_tool(self, tool_name: str, **kwargs: Any) -> Any:
        """
        Executer un outil du serveur par son nom.
        A surcharger dans les implementations concretes.
        """
        raise NotImplementedError(
            f"Tool '{tool_name}' not implemented in {self.CONNECTOR_ID}"
        )
