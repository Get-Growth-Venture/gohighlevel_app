"""Publish the in-app GoHighLevel setup guide on sites that already exist."""

from __future__ import annotations

from gohighlevel_app.install import ensure_setup_page


def execute() -> None:
    ensure_setup_page()
