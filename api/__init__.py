"""
API package -- Flask application factory.

Usage:
    from api import create_app
    app = create_app()
"""

import logging
import os
import secrets
from urllib.parse import urlsplit

from flask import Flask, jsonify, request

from api.demo import init_demo_mode, is_demo_mode
from api.services.rag import rag_service
from api.blueprints.chat import chat_bp
from api.blueprints.copilot import copilot_bp
from api.blueprints.evaluation import eval_bp
from api.blueprints.config import config_bp
from api.blueprints.connectors import connectors_bp
from api.blueprints.youtube import youtube_bp
from api.blueprints.notion import notion_bp
from api.blueprints.google_drive import gdrive_bp
from api.blueprints.gmail import gmail_bp

logger = logging.getLogger(__name__)


def _origin_allowed(origin: str, demo: bool) -> bool:
    """True si la page qui appelle l'API est l'application elle-même.

    En local, comparer à l'hôte demandé ne suffirait pas : un autre site peut faire
    pointer son propre nom vers cette machine.
    """
    if origin == os.getenv("CORS_ORIGIN", ""):
        return True
    try:
        parts = urlsplit(origin)
        local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    except ValueError:
        return False
    return local or (demo and parts.netloc == request.host)


def create_app() -> Flask:
    """Application factory -- creates and configures the Flask instance."""
    dist_dir = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "frontend", "dist"
    )

    app = Flask(
        __name__,
        template_folder=dist_dir,
        static_folder=os.path.join(dist_dir, "assets"),
    )
    app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)

    if not os.getenv("FLASK_SECRET_KEY"):
        logger.warning(
            "FLASK_SECRET_KEY not set — using random key. "
            "Sessions will not survive restarts."
        )

    # -- CORS headers for development --------------------------------------
    @app.after_request
    def add_cors_headers(response):
        origin = os.getenv("CORS_ORIGIN", "")
        if origin:
            response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return response

    demo = is_demo_mode()

    # -- Requests sent by another website's page ----------------------------
    @app.before_request
    def refuse_foreign_origins():
        origin = request.headers.get("Origin")
        if origin and request.path.startswith("/api/") and not _origin_allowed(origin, demo):
            return jsonify({"error": "Origine refusée : cette API ne répond qu'à son interface."}), 403
        return None

    # -- Public demo restrictions (DEMO_MODE=1) -----------------------------
    if demo:
        init_demo_mode(app)

    # -- Initialise shared services -----------------------------------------
    rag_service.init_app(app)

    # -- Register blueprints ------------------------------------------------
    app.register_blueprint(chat_bp, url_prefix="/api")
    app.register_blueprint(copilot_bp, url_prefix="/api")
    app.register_blueprint(eval_bp, url_prefix="/api")
    app.register_blueprint(config_bp, url_prefix="/api")
    app.register_blueprint(connectors_bp, url_prefix="/api")
    app.register_blueprint(youtube_bp, url_prefix="/api")
    app.register_blueprint(notion_bp, url_prefix="/api")
    app.register_blueprint(gdrive_bp, url_prefix="/api")
    app.register_blueprint(gmail_bp, url_prefix="/api")

    # -- Initialise Connector registry (inutile en demo : endpoints desactives) --
    if not demo:
        _init_connectors(app)

    # -- SPA catch-all routes -----------------------------------------------
    _register_spa_routes(app, dist_dir)

    return app


def _init_connectors(app: Flask) -> None:
    """Discover and configure all connectors from config.yaml."""
    try:
        import connectors.discovery  # noqa: F401  -- auto-registers all servers
        from connectors import connector_registry
        from core.config import load_config

        config = load_config()
        connectors_config = config.get("connectors", {})
        connector_registry.configure_all(connectors_config)
        logger.info(f"Connector registry: {connector_registry.stats}")
    except Exception as exc:
        logger.warning(f"Connector initialization skipped: {exc}")


def _register_spa_routes(app: Flask, dist_dir: str) -> None:
    """Register routes that serve the React single-page application."""
    from flask import send_from_directory

    @app.route("/")
    def serve_index():
        index_path = os.path.join(dist_dir, "index.html")
        if os.path.exists(index_path):
            return send_from_directory(dist_dir, "index.html")
        return "Frontend not built. Run: cd frontend && npm run build", 500

    @app.route("/assets/<path:path>")
    def serve_assets(path: str):
        assets_dir = os.path.join(dist_dir, "assets")
        if os.path.exists(assets_dir):
            return send_from_directory(assets_dir, path)
        return "Asset not found", 404

    # Catch-all for client-side routing (React Router)
    @app.route("/<path:path>")
    def spa_fallback(path: str):
        """Forward unknown paths to React Router."""
        # Don't catch API routes or actual static files
        if path.startswith("api/") or path.startswith("assets/"):
            return "Not found", 404
        index_path = os.path.join(dist_dir, "index.html")
        if os.path.exists(index_path):
            return send_from_directory(dist_dir, "index.html")
        return "Frontend not built. Run: cd frontend && npm run build", 500
