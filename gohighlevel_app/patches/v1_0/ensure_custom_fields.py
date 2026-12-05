"""Idempotent patch: make sure the connector's custom fields exist."""
from gohighlevel_app.install import ensure_custom_fields


def execute():
    ensure_custom_fields()
