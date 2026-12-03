"""Document events: the outbound half of the sync.

Nothing here ever raises. A failed push must not block the user's save —
that mistake is exactly what broke the previous version of this app.
"""

from __future__ import annotations

import frappe

SYNC_FIELD = "custom_custom_gohighlevel_locationid"


def _skip(doc) -> bool:
    if frappe.flags.get("ignore_ghl_sync"):
        return True
    if doc.flags.get("ignore_ghl_sync"):
        return True
    if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch:
        return True
    if not doc.get(SYNC_FIELD):
        return True
    if doc.get("custom_ghl_deleted"):
        return True
    return False


def _enqueue(method: str, docname: str, **kwargs) -> None:
    """Queue one job per document; a second save replaces the pending one."""
    try:
        frappe.enqueue(
            method,
            queue="short",
            timeout=300,
            job_id=f"ghl:{docname}",
            docname=docname,
            **kwargs,
        )
    except Exception:
        frappe.logger("gohighlevel").error(
            "Could not queue %s for %s", method, docname, exc_info=True
        )


def after_insert(doc, method=None):
    if _skip(doc):
        return
    _enqueue("gohighlevel_app.service.push_contact", doc.name)


def on_update(doc, method=None):
    if _skip(doc):
        return
    _enqueue("gohighlevel_app.service.push_contact", doc.name)


def on_trash(doc, method=None):
    if _skip(doc):
        return
    ghl_id = doc.get("custom_gohighlevel_contact_id")
    location_id = doc.get(SYNC_FIELD)
    if not ghl_id or not location_id:
        return
    try:
        frappe.enqueue(
            "gohighlevel_app.service.delete_by_id",
            queue="short",
            timeout=300,
            ghl_id=ghl_id,
            location_id=location_id,
            docname=doc.name,
            job_id=f"ghl-del:{ghl_id}",
        )
    except Exception:
        frappe.logger("gohighlevel").error("Could not queue delete for %s", doc.name, exc_info=True)
