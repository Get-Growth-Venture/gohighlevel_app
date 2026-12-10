"""Document events: the outbound half of the sync.

Nothing here ever raises. A failed push must not block the user's save —
that mistake is exactly what broke the previous version of this app.
"""

from __future__ import annotations

import frappe

from .constants import BULK_DELETE_LIMIT, BULK_DELETE_WINDOW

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


def _default_location(doc):
    """With exactly one enabled location, a new contact belongs to it.

    Asking a user to pick the location by hand is a trap: the field looks
    optional, the contact silently never syncs, and nothing tells them why.
    """
    if doc.get(SYNC_FIELD):
        return doc.get(SYNC_FIELD)
    locations = frappe.get_all(
        "GoHighLevel Set", filters={"enabled": 1}, pluck="location_id", limit=2
    )
    if len(locations) != 1:
        return None
    frappe.db.set_value("Contact", doc.name, SYNC_FIELD, locations[0], update_modified=False)
    doc.set(SYNC_FIELD, locations[0])
    return locations[0]


def after_insert(doc, method=None):
    if frappe.flags.get("ignore_ghl_sync") or doc.flags.get("ignore_ghl_sync"):
        return
    if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch:
        return
    if doc.get("custom_ghl_deleted"):
        return
    if not _default_location(doc):
        return
    _enqueue("gohighlevel_app.service.push_contact", doc.name)


def on_update(doc, method=None):
    if _skip(doc):
        return
    _enqueue("gohighlevel_app.service.push_contact", doc.name)


def _delete_limit(location_id: str) -> int:
    """How many deletions stop looking like work and start looking like an accident.

    A fixed number is wrong for both ends of the range: 25 is nothing to a
    20,000 contact account and everything to a 60 contact one. Two percent of
    the location, floored at 25, adapts without needing configuration.
    """
    cache = frappe.cache()
    key = f"ghl:delete-limit:{location_id}"
    cached = cache.get_value(key)
    if cached:
        return int(cached)

    total = frappe.db.count(
        "Contact", {"custom_custom_gohighlevel_locationid": location_id}
    ) or 0
    limit = max(BULK_DELETE_LIMIT, int(total * 0.02))
    cache.set_value(key, limit, expires_in_sec=BULK_DELETE_WINDOW)
    return limit


def _bulk_delete_guard(location_id: str) -> bool:
    """Stop a mass deletion in Frappe from wiping GoHighLevel."""
    key = f"ghl:delete-count:{location_id}"
    cache = frappe.cache()
    count = cache.incrby(key, 1)
    if count == 1:
        cache.expire(key, BULK_DELETE_WINDOW)

    limit = _delete_limit(location_id)
    if count <= limit:
        return True

    if count == limit + 1:
        from . import sync_log

        sync_log.log(
            "Outbound", "Skipped", "ContactDelete", None, None,
            f"{count} contacts were deleted in {BULK_DELETE_WINDOW // 60} minutes "
            f"(limit for this location: {limit}). Deletions are no longer sent to "
            "GoHighLevel. Set Sync Direction to 'GHL to Frappe' if this was intended.",
            location_id=location_id,
        )
    return False


def on_trash(doc, method=None):
    if _skip(doc):
        return
    ghl_id = doc.get("custom_gohighlevel_contact_id")
    location_id = doc.get(SYNC_FIELD)
    if not ghl_id or not location_id:
        return

    from . import service

    settings = service.get_settings(location_id, require_enabled=False)
    if not settings or not service.allows_outbound(settings):
        # Frappe is not allowed to write to this location: deleting here must
        # never delete there.
        return
    if not _bulk_delete_guard(location_id):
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


def stamp_local_edit(doc, method=None):
    """Remember when a person last edited this contact in the ERP.

    Sync writes carry ignore_ghl_sync and are skipped, so the stamp only moves
    when somebody actually typed something. The conflict policy compares this
    against the GoHighLevel timestamp instead of `modified`, which our own
    writes would otherwise push into the future.
    """
    if getattr(doc.flags, "ignore_ghl_sync", False):
        return
    doc.custom_ghl_erp_edited_at = frappe.utils.now_datetime()
