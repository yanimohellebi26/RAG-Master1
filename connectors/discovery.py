"""Enregistre les connecteurs dans le registre global (effet de l'import)."""

from connectors.gmail import GmailConnector
from connectors.google_drive import GoogleDriveConnector
from connectors.notion import NotionConnector
from connectors.registry import connector_registry
from connectors.youtube_transcript import YouTubeTranscriptConnector

ALL_CONNECTORS = [
    GmailConnector,
    YouTubeTranscriptConnector,
    NotionConnector,
    GoogleDriveConnector,
]


def register_all() -> None:
    """Enregistrer tous les connecteurs dans le registre global."""
    for connector_class in ALL_CONNECTORS:
        connector_registry.register(connector_class)


register_all()
