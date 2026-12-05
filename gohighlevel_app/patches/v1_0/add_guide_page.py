"""Put the setup guide and sync scope on the workspace page."""

from __future__ import annotations

from gohighlevel_app.install import ensure_workspace_docs


def execute() -> None:
    ensure_workspace_docs()
