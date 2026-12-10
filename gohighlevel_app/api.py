"""HTTP entry points: the GoHighLevel webhook and the manual sync buttons."""

from __future__ import annotations

import frappe

from . import service, sync_log
from .client import GHLAPIError
from .constants import DEFAULT_CONFLICT_POLICY

SETTINGS_DOCTYPE = "GoHighLevel Set"


def _payload() -> dict:
    try:
        data = frappe.request.get_json(silent=True)
    except Exception:
        data = None
    if not data:
        data = dict(frappe.form_dict or {})
    return dict(data or {})


def _event_name(payload: dict) -> str:
    event = payload.get("type") or payload.get("event")
    if not event:
        workflow = payload.get("workflow") or {}
        if isinstance(workflow, dict):
            event = workflow.get("name")
    return (event or "").strip()


def _location_id(payload: dict) -> str | None:
    location = payload.get("locationId") or payload.get("location_id")
    if not location:
        block = payload.get("location") or {}
        if isinstance(block, dict):
            location = block.get("id")
    return location


def _contact_id(payload: dict) -> str | None:
    return payload.get("id") or payload.get("contact_id") or payload.get("contactId")


def _log_paused_once(event, contact_id, payload) -> None:
    """Record a paused-location event once per ten minutes, not once per retry."""
    key = f"ghl:paused-log:{event}:{contact_id}"
    cache = frappe.cache()
    if cache.get_value(key):
        return
    cache.set_value(key, 1, expires_in_sec=600)
    sync_log.log("Inbound", "Skipped", event or "UnknownEvent", contact_id, None,
                 "PAUSED: event rejected with 503 so GoHighLevel retries it instead of losing it",
                 payload)


def _normalise_key(value) -> str:
    """Keys are hex: case and stray spaces must not decide whether a call works."""
    return str(value or "").strip().lower()


def _supplied_key(payload: dict) -> str:
    return (
        frappe.request.args.get("key")
        or payload.get("key")
        or frappe.get_request_header("X-GHL-Key")
        or ""
    )


def _settings_for_request(location_id: str | None, payload: dict):
    """Resolve the location either from the payload or from the webhook key.

    A GoHighLevel workflow webhook is built per location and cannot always
    interpolate the location id, but the URL we hand out already carries
    ?key=<webhook_key>, so the key alone identifies the location.
    """
    if location_id:
        settings = service.get_settings(location_id, require_enabled=False)
        if settings:
            return settings
    key = _normalise_key(_supplied_key(payload))
    if key:
        rows = frappe.db.sql(
            """select name, location_id, webhook_key, enabled
               from `tabGoHighLevel Set` where lower(trim(webhook_key)) = %s limit 1""",
            (key,),
            as_dict=True,
        )
        if rows:
            return rows[0]
    return None


def _authorised(settings, payload: dict) -> tuple[bool, str]:
    """Fail closed: an unconfigured location or a wrong key is rejected."""
    if not settings:
        return False, "unknown location (no matching webhook key)"

    expected = settings.get("webhook_key")
    if not expected:
        return False, "webhook key not configured for this location"

    if _normalise_key(_supplied_key(payload)) != _normalise_key(expected):
        return False, "invalid webhook key"
    return True, ""


@frappe.whitelist(allow_guest=True, methods=["POST", "PUT"])
def webhook():
    """Single entry point for every GoHighLevel event.

    Responds 200 for anything we intentionally ignore so that GHL does not
    retry forever, and 403 for authentication failures.
    """
    payload = _payload()
    event = _event_name(payload)
    location_id = _location_id(payload)
    contact_id = _contact_id(payload)

    # Installation events arrive before any token exists: only record them.
    if event == "INSTALL":
        _handle_install(location_id, payload)
        return {"ok": True, "handled": "install"}

    if event == "UNINSTALL":
        _handle_uninstall(location_id)
        return {"ok": True, "handled": "uninstall"}

    settings = _settings_for_request(location_id, payload)
    if settings:
        location_id = settings.get("location_id") or location_id

    if settings and not settings.get("enabled"):
        # A paused location must not swallow events: GoHighLevel deletes cannot
        # be recovered by listing contacts, so an event answered with 200 and
        # dropped is lost forever. Answering 503 makes GoHighLevel retry, which
        # buffers the events for as long as its retry window allows.
        _log_paused_once(event, contact_id, payload)
        frappe.local.response["http_status_code"] = 503
        return {"ok": False, "error": "location paused, retry later"}

    allowed, reason = _authorised(settings, payload)
    if not allowed:
        sync_log.log("Inbound", "Failed", event or "UnknownEvent", contact_id, None, f"Rejected: {reason}", payload)
        frappe.local.response["http_status_code"] = 403
        return {"ok": False, "error": reason}

    if not contact_id:
        sync_log.log("Inbound", "Skipped", event or "UnknownEvent", None, None, "No contact id in payload", payload)
        return {"ok": True, "handled": "ignored", "reason": "no contact id"}

    try:
        if event == "ContactDelete":
            result = service.mark_deleted(contact_id, location_id, event=event)
        else:
            result = _fetch_and_upsert(contact_id, location_id, event)
    except Exception as exc:
        # Never raise: a 500 makes GHL retry and can flood the queue.
        sync_log.log("Inbound", "Failed", event or "UnknownEvent", contact_id, None, str(exc), payload)
        return {"ok": False, "error": str(exc)[:300]}

    return {"ok": True, "handled": result.get("status"), "contact": result.get("name")}


@frappe.whitelist()
def reset_webhook_key(location_id: str) -> dict:
    """Issue a new key, invalidating every URL handed out so far.

    Pausing a location is what the Enabled checkbox is for: the key is kept so
    the workflow already configured in GoHighLevel keeps working when sync is
    switched back on. Resetting the key is the destructive action, used when a
    URL leaked or the location is being handed to someone else.
    """
    frappe.only_for(("System Manager",))
    if not frappe.db.exists(SETTINGS_DOCTYPE, location_id):
        frappe.throw(f"Unknown location {location_id}")

    doc = frappe.get_doc(SETTINGS_DOCTYPE, location_id)
    doc.webhook_key = frappe.generate_hash(length=32)
    doc.flags.ignore_ghl_sync = True
    doc.save(ignore_permissions=True)

    sync_log.log("System", "Success", "ResetWebhookKey", None, None,
                 "Webhook key rotated. Update the URL in GoHighLevel.",
                 location_id=location_id)
    return {"ok": True, "webhook_key": doc.webhook_key}


def _fetch_and_upsert(contact_id: str, location_id: str, event: str) -> dict:
    """GHL webhooks carry a partial record, so always pull the full contact."""
    try:
        client = service.client_for(location_id, require_enabled=False)
        contact = client.get_contact(contact_id)
    except GHLAPIError as exc:
        if exc.status == 404:
            return service.mark_deleted(contact_id, location_id, event=event)
        raise
    if not contact:
        return service.mark_deleted(contact_id, location_id, event=event)
    return service.upsert_from_ghl(contact, location_id, event=event)


def _handle_install(location_id: str | None, payload: dict) -> None:
    if not location_id:
        sync_log.log("Inbound", "Failed", "INSTALL", None, None, "Install event without location id", payload)
        return
    if frappe.db.exists("GoHighLevel Set", location_id):
        sync_log.log("Inbound", "Skipped", "INSTALL", None, None, "Location already configured")
        return
    doc = frappe.new_doc("GoHighLevel Set")
    doc.location_id = location_id
    doc.location_name = payload.get("companyName") or location_id
    doc.enabled = 0  # enabled only after the token is filled in
    doc.conflict_policy = DEFAULT_CONFLICT_POLICY
    doc.webhook_key = frappe.generate_hash(length=32)
    doc.insert(ignore_permissions=True)
    sync_log.log("Inbound", "Success", "INSTALL", None, None, f"Location {location_id} registered")


def _handle_uninstall(location_id: str | None) -> None:
    if not location_id:
        return
    name = frappe.db.get_value("GoHighLevel Set", {"location_id": location_id}, "name")
    if name:
        frappe.db.set_value("GoHighLevel Set", name, "enabled", 0, update_modified=False)
        sync_log.log("Inbound", "Success", "UNINSTALL", None, None, f"Location {location_id} disabled")


# ---------------------------------------------------------------------------
# Manual actions (desk UI)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def sync_contact(contact: str) -> dict:
    """Push one contact to GoHighLevel from the Contact form button."""
    frappe.has_permission("Contact", "write", doc=contact, throw=True)
    return service.push_contact(contact)


@frappe.whitelist()
def sync_location(location_id: str) -> dict:
    """Pull every contact of one location now."""
    frappe.only_for("System Manager")
    frappe.enqueue(
        "gohighlevel_app.service.pull_location",
        queue="long",
        timeout=3600,
        location_id=location_id,
    )
    return {"status": "queued", "location_id": location_id}


@frappe.whitelist()
def retry_failed_log(log_name: str) -> dict:
    """Re-run a failed inbound event straight from the sync log."""
    frappe.only_for("System Manager")
    row = frappe.get_doc("GoHighLevel Sync Log", log_name)
    if not row.ghl_contact_id:
        frappe.throw("This log entry has no contact id to retry")
    if not row.location_id:
        frappe.throw("This log entry has no location id")
    client = service.client_for(row.location_id, require_enabled=False)
    contact = client.get_contact(row.ghl_contact_id)
    if not contact:
        frappe.throw("Contact no longer exists in GoHighLevel")
    return service.upsert_from_ghl(contact, row.location_id, event="ManualRetry")


@frappe.whitelist()
def detach_and_delete(location_id: str) -> dict:
    """Clear every link to a location, then delete it.

    The plain Delete button either refuses (links exist) or cascades and removes
    the contacts. This does the only safe middle: detach, then delete.
    """
    frappe.only_for(("System Manager",))
    if not frappe.db.exists(SETTINGS_DOCTYPE, location_id):
        frappe.throw(f"Unknown location {location_id}")

    linked = frappe.db.count("Contact", {"custom_custom_gohighlevel_locationid": location_id})
    frappe.db.sql(
        """update `tabContact` set custom_custom_gohighlevel_locationid = NULL
           where custom_custom_gohighlevel_locationid = %s""",
        (location_id,),
    )
    frappe.db.commit()

    frappe.flags.ghl_detach_on_delete = True
    try:
        # links are gone by now, so a plain delete is safe
        frappe.delete_doc(SETTINGS_DOCTYPE, location_id, force=True,
                          ignore_permissions=True)
        frappe.db.commit()
    finally:
        frappe.flags.ghl_detach_on_delete = False

    frappe.clear_cache(doctype="Contact")
    return {"ok": True, "detached_contacts": int(linked), "deleted": location_id}


@frappe.whitelist()
def purge_location(location_id: str) -> dict:
    """Delete a location and everything the sync created for it.

    Contacts that carry this location, and the addresses written for them, are
    removed first; nothing else is touched. Runs in the background because a
    location can hold thousands of contacts.
    """
    frappe.only_for(("System Manager",))
    if not frappe.db.exists(SETTINGS_DOCTYPE, location_id):
        frappe.throw(f"Unknown location {location_id}")

    frappe.enqueue(
        "gohighlevel_app.api._purge_location",
        queue="long",
        timeout=7200,
        location_id=location_id,
        job_id=f"ghl:purge:{location_id}",
    )
    return {"status": "queued", "location_id": location_id}


def _purge_location(location_id: str) -> dict:
    frappe.flags.ignore_ghl_sync = True
    frappe.local.flags.ignore_ghl_sync = True

    contacts = frappe.get_all(
        "Contact",
        filters={
            "custom_custom_gohighlevel_locationid": location_id,
            "custom_ghl_sync_origin": "GHL",
        },
        pluck="name",
        limit=0,
    )
    # Records that were created in this ERP and merely linked to GoHighLevel
    # stay: the connection did not bring them in, so removing it must not
    # remove them.
    kept = frappe.db.count(
        "Contact",
        {"custom_custom_gohighlevel_locationid": location_id,
         "custom_ghl_sync_origin": ["!=", "GHL"]},
    )
    # A contact that some other document already points at (an address, a
    # project, an invoice) must not disappear underneath it: skip it and say so
    # instead of deleting and leaving a dangling link behind.
    referenced = {
        row[0]
        for row in frappe.db.sql(
            """select distinct link_name from `tabDynamic Link`
               where link_doctype = 'Contact' and ifnull(link_name, '') != ''"""
        )
    }

    deleted_contacts = 0
    skipped_contacts = 0
    for index, name in enumerate(contacts):
        if name in referenced:
            skipped_contacts += 1
            continue
        try:
            frappe.delete_doc("Contact", name, force=True, ignore_permissions=True,
                              ignore_on_trash=True)
            deleted_contacts += 1
        except Exception:
            frappe.log_error(title="gohighlevel_app: purge contact",
                             message=f"{name}\n{frappe.get_traceback()}")
        if index % 200 == 199:
            frappe.db.commit()

    addresses = frappe.get_all(
        "Address",
        filters={"locationid": location_id, "custom_ghl_contact_id": ["!=", ""]},
        pluck="name",
        limit=0,
    )
    for name in addresses:
        try:
            frappe.delete_doc("Address", name, force=True, ignore_permissions=True)
        except Exception:
            pass
    frappe.db.commit()

    frappe.db.sql(
        """update `tabContact` set custom_custom_gohighlevel_locationid = NULL
           where custom_custom_gohighlevel_locationid = %s""",
        (location_id,),
    )
    frappe.db.commit()

    frappe.flags.ghl_detach_on_delete = True
    try:
        frappe.delete_doc(SETTINGS_DOCTYPE, location_id, force=True, ignore_permissions=True)
        frappe.db.commit()
    finally:
        frappe.flags.ghl_detach_on_delete = False

    sync_log.log("System", "Success", "PurgeLocation", None, None,
                 f"Deleted location {location_id}: {deleted_contacts} contacts created by the sync, "
                 f"{len(addresses)} addresses, {kept} ERP contacts detached, "
                 f"{skipped_contacts} contacts kept because other records use them",
                 location_id=location_id)
    frappe.clear_cache(doctype="Contact")
    return {"deleted_contacts": deleted_contacts, "deleted_addresses": len(addresses),
            "detached_contacts": int(kept), "kept_in_use": skipped_contacts}
