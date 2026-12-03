"""Sync log helper: every meaningful sync decision leaves a row behind."""

from __future__ import annotations

import json

import frappe

from .constants import MAX_LOG_PAYLOAD

DOCTYPE = "GoHighLevel Sync Log"


def log(
    direction: str,
    status: str,
    event: str = "",
    ghl_contact_id: str | None = None,
    contact: str | None = None,
    message: str = "",
    payload=None,
    location_id: str | None = None,
) -> None:
    """Write one sync log row. Never raises: logging must not break a sync."""
    try:
        body = ""
        if payload is not None:
            try:
                body = json.dumps(payload, ensure_ascii=False, default=str)
            except (TypeError, ValueError):
                body = str(payload)
            body = body[:MAX_LOG_PAYLOAD]

        frappe.get_doc(
            {
                "doctype": DOCTYPE,
                "direction": direction,
                "status": status,
                "event": event,
                "ghl_contact_id": ghl_contact_id,
                "location_id": location_id,
                "contact": contact,
                "message": (message or "")[:2000],
                "payload": body,
            }
        ).insert(ignore_permissions=True)
    except Exception:  # pragma: no cover - logging must never propagate
        frappe.logger("gohighlevel").error(
            "Failed to write sync log: %s", frappe.get_traceback(), exc_info=True
        )
