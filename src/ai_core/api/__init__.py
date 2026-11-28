"""API Interface Layer — Camada HTTP FastAPI do AI Engineering Core."""

from ai_core.api.app import app, create_app
from ai_core.api.dashboard import (
    DASHBOARD_PRESETS,
    DASHBOARD_SECURITY_HEADERS,
    render_dashboard_html,
)

__all__ = [
    "DASHBOARD_PRESETS",
    "DASHBOARD_SECURITY_HEADERS",
    "app",
    "create_app",
    "render_dashboard_html",
]
