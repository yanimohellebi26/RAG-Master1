"""
Connecteur -- Gmail / Email.

Gestion des mails : lire, envoyer, trier, resumer, repondre.
Utilise le GmailService (IMAP/SMTP + App Password) en interne.
"""

from __future__ import annotations

from typing import Any

from connectors.base import BaseConnector, ToolDefinition


class GmailConnector(BaseConnector):
    CONNECTOR_ID = "gmail"
    CONNECTOR_NAME = "Gmail"
    CATEGORY = "personal"
    DESCRIPTION = "Gestion complete des mails (lire, envoyer, trier, resumer)"

    def tools(self) -> list[ToolDefinition]:
        return [
            ToolDefinition(
                name="read_emails",
                description="Lire les mails recents (date_filter : today, week ou month)",
                parameters={"date_filter": "str", "page": "int", "page_size": "int"},
            ),
            ToolDefinition(
                name="send_email",
                description="Envoyer un email",
                parameters={"to": "str", "subject": "str", "body": "str"},
                required_params=["to", "subject", "body"],
            ),
            ToolDefinition(
                name="summarize_emails",
                description="Resumer les mails recents",
                parameters={"max_results": "int"},
            ),
        ]

    async def connect(self) -> bool:
        """Connect via GmailService (IMAP App Password)."""
        try:
            from api.services.gmail import gmail_service
            if not gmail_service.available:
                self.logger.warning("Gmail credentials missing in .env")
                return False
            success = gmail_service.connect()
            if success:
                self._connected = True
            return success
        except Exception as exc:
            self.logger.error("Gmail connect failed: %s", exc)
            return False

    async def execute_tool(self, tool_name: str, **kwargs: Any) -> Any:
        from api.services.gmail import gmail_service

        actions = {
            "read_emails": gmail_service.fetch_emails,
            "send_email": gmail_service.send_email,
            "summarize_emails": gmail_service.summarize_unread,
        }
        if tool_name not in actions:
            raise NotImplementedError(f"Unknown tool: {tool_name}")
        return actions[tool_name](**kwargs)

    async def disconnect(self) -> None:
        self._connected = False

    async def health(self) -> bool:
        """Check connection by delegating to the service."""
        if not self.is_connected:
            return False
        try:
            from api.services.gmail import gmail_service
            return gmail_service.connected
        except Exception:
            return False
