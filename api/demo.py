"""
Mode demo public -- active par la variable d'environnement DEMO_MODE=1.

En mode demo :
- seuls le chat, la configuration et la lecture des resultats d'evaluation sont
  accessibles ; Gmail, Google Drive, Notion, YouTube, Copilot, les connecteurs et le
  lancement d'une evaluation repondent 403 ;
- chaque adresse IP dispose d'un quota de questions par jour
  (DEMO_DAILY_QUOTA, 20 par defaut) ; au-dela, /api/chat repond 429 ;
- l'historique de conversation n'est pas partage entre visiteurs, et le
  re-ranking et la compression sont desactives (voir api/blueprints/chat.py).

Le compteur est en memoire : lancer un seul processus (plusieurs threads)
pour qu'il soit commun a toutes les requetes.
"""

from __future__ import annotations

import os
import threading
from datetime import date

from flask import Flask, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix

DEFAULT_DAILY_QUOTA = 20

# En demo, une question = au plus deux appels LLM (reformulation + reponse) :
# re-ranking et compression desactives, nombre de sources plafonne.
DEMO_MAX_SOURCES = 10

# (methode, chemin) autorises en mode demo.
DEMO_ALLOWED_ENDPOINTS: frozenset[tuple[str, str]] = frozenset({
    ("POST", "/api/chat"),
    ("POST", "/api/clear"),
    ("GET", "/api/config"),
    ("GET", "/api/eval/latest"),
    ("GET", "/api/eval/history"),
})

# Endpoints qui consomment le quota (appels au LLM).
QUOTA_ENDPOINTS: frozenset[tuple[str, str]] = frozenset({
    ("POST", "/api/chat"),
})


def is_demo_mode() -> bool:
    """True si DEMO_MODE vaut 1, true ou yes."""
    return os.getenv("DEMO_MODE", "").strip().lower() in ("1", "true", "yes")


class DailyIPQuota:
    """Compteur de requetes par adresse IP, remis a zero chaque jour."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._lock = threading.Lock()
        self._day = date.today()
        self._counts: dict[str, int] = {}

    def consume(self, ip: str) -> tuple[bool, int]:
        """Consomme une unite pour *ip*. Renvoie (autorise, restant)."""
        with self._lock:
            today = date.today()
            if today != self._day:
                self._day = today
                self._counts.clear()
            used = self._counts.get(ip, 0)
            if used >= self.limit:
                return False, 0
            self._counts[ip] = used + 1
            return True, self.limit - used - 1


def init_demo_mode(app: Flask) -> None:
    """Active les restrictions du mode demo sur *app*."""
    # Derriere le proxy de l'hebergeur (Render, Hugging Face...) : l'IP du
    # client est la derniere valeur de X-Forwarded-For ajoutee par le proxy.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    limit = int(os.getenv("DEMO_DAILY_QUOTA", str(DEFAULT_DAILY_QUOTA)))
    quota = DailyIPQuota(limit)
    app.config["DEMO_MODE"] = True
    app.extensions["demo_quota"] = quota

    @app.before_request
    def _demo_guard():
        if not request.path.startswith("/api/") or request.method == "OPTIONS":
            return None

        endpoint = (request.method, request.path.rstrip("/"))
        if endpoint not in DEMO_ALLOWED_ENDPOINTS:
            return jsonify({"error": "Fonction desactivee dans la demo publique."}), 403

        if endpoint in QUOTA_ENDPOINTS:
            allowed, remaining = quota.consume(request.remote_addr or "inconnue")
            if not allowed:
                return jsonify({
                    "error": (
                        f"Quota de la demo atteint ({quota.limit} questions par jour). "
                        "Revenez demain ou installez le projet en local."
                    ),
                }), 429
            request.environ["demo.quota_remaining"] = remaining
        return None

    @app.after_request
    def _demo_quota_header(response):
        remaining = request.environ.get("demo.quota_remaining")
        if remaining is not None:
            response.headers["X-Demo-Quota-Remaining"] = str(remaining)
        return response
