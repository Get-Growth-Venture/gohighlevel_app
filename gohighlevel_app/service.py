"""Database side of the connector: the only module that writes Contact/Address.

Every write that originates from GoHighLevel is marked with
``doc.flags.ignore_ghl_sync = True`` so the outbound hook never fires for it.
That flag is the first and most important loop breaker.
"""

from __future__ import annotations

from datetime import timezone
from zoneinfo import ZoneInfo

import frappe

from . import mapper, sync_log
from .client import GHLAPIError, GHLClient
from .constants import (
    BULK_DELETE_LIMIT,
    DEFAULT_CONFLICT_POLICY,
    DEFAULT_SYNC_DIRECTION,
    SHARED_FIELDS,
)

CONTACT_SHARED = ("first_name", "last_name", "full_name", "email_id", "phone")
ADDRESS_SHARED = ("address_line1", "city", "state", "pincode", "country_code")
SETTINGS_DOCTYPE = "GoHighLevel Set"
COMMIT_EVERY = 200


# ---------------------------------------------------------------------------
# Settings / client
# ---------------------------------------------------------------------------
def get_settings(location_id: str, require_enabled: bool = True) -> dict | None:
    if not location_id:
        return None
    filters = {"location_id": location_id}
    if require_enabled:
        filters["enabled"] = 1
    rows = frappe.get_all(
        SETTINGS_DOCTYPE,
        filters=filters,
        fields=[
            "name",
            "location_id",
            "enabled",
            "conflict_policy",
            "sync_direction",
            "webhook_key",
        ],
        limit=1,
    )
    return rows[0] if rows else None


def client_for(location_id: str, require_enabled: bool = True) -> GHLClient:
    settings = get_settings(location_id, require_enabled)
    if not settings:
        raise GHLAPIError(f"No enabled GoHighLevel location configured for {location_id}")
    token = frappe.get_doc(SETTINGS_DOCTYPE, settings["name"]).get_password(
        "private_token", raise_exception=False
    )
    if not token:
        raise GHLAPIError(f"Location {location_id} has no private integration token")
    return GHLClient(token)


def _policy(settings: dict | None) -> str:
    return (settings or {}).get("conflict_policy") or DEFAULT_CONFLICT_POLICY


def _direction(settings: dict | None) -> str:
    return (settings or {}).get("sync_direction") or DEFAULT_SYNC_DIRECTION


def allows_inbound(settings: dict | None) -> bool:
    return _direction(settings) != "Frappe to GHL"


def allows_outbound(settings: dict | None) -> bool:
    return _direction(settings) != "GHL to Frappe"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _local_to_utc(value):
    """Convert a naive site-timezone datetime into an aware UTC datetime."""
    if not value:
        return None
    parsed = frappe.utils.get_datetime(value)
    try:
        tz = ZoneInfo(frappe.utils.get_system_timezone())
        return parsed.replace(tzinfo=tz).astimezone(timezone.utc)
    except Exception:
        return parsed.replace(tzinfo=timezone.utc)


def _country_name(code: str | None) -> str | None:
    """Convert an ISO-2 country code into an ERPNext Country document name."""
    if not code:
        return None
    code = str(code).strip()
    for candidate in (code.lower(), code.upper(), code):
        name = frappe.db.get_value("Country", {"code": candidate}, "name")
        if name:
            return name
    return frappe.db.get_value("Country", {"name": code.title()}, "name")


def _address_values(doc) -> dict:
    """Read the address fields of a Contact into the shared-fields keyspace."""
    values = {field: None for field in ADDRESS_SHARED}
    if not doc or not doc.get("address"):
        return values
    row = frappe.db.get_value(
        "Address",
        doc.get("address"),
        ["address_line1", "city", "state", "pincode", "country"],
        as_dict=True,
    )
    if not row:
        return values
    values["address_line1"] = row.address_line1
    values["city"] = row.city
    values["state"] = row.state
    values["pincode"] = row.pincode
    if row.country:
        code = frappe.db.get_value("Country", row.country, "code")
        values["country_code"] = mapper.normalize("country_code", code or row.country)
    return values


def _local_shared(doc) -> dict:
    """Local view of every shared field, contact side and address side."""
    values = {field: doc.get(field) for field in CONTACT_SHARED}
    values.update(_address_values(doc))
    return values


def _canonical_hash(values: dict) -> str:
    """Hash of the shared-field view, identical on both sides of the sync."""
    return mapper.payload_hash({field: values.get(field) for field in SHARED_FIELDS})


def _split_name(full_name: str) -> tuple[str, str]:
    parts = (full_name or "").split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def _sync_channels(doc, contact: dict) -> bool:
    """Keep the primary e-mail/phone and the child tables in step with GHL.

    Frappe recomputes Contact.phone / email_id from the child tables on every
    save, so the child row is what decides. The incoming value is promoted to
    primary; numbers and addresses already on file are kept as secondary ones,
    so an ERP-side addition is never silently dropped by a sync.
    """
    changed = False

    emails = mapper._collect_emails(contact)
    if emails:
        wanted = mapper.normalize("email_id", emails[0])
        rows = doc.get("email_ids") or []
        primary = next((r for r in rows if r.is_primary), None)
        if not primary or mapper.normalize("email_id", primary.email_id) != wanted:
            ordered = [{"email_id": emails[0], "is_primary": 1}]
            seen = {wanted}
            for row in rows:
                key = mapper.normalize("email_id", row.email_id)
                if row.email_id and key not in seen:
                    ordered.append({"email_id": row.email_id, "is_primary": 0})
                    seen.add(key)
            doc.set("email_ids", ordered)
            changed = True
        if doc.get("email_id") != emails[0]:
            doc.email_id = emails[0]
            changed = True

    phone = contact.get("phone")
    if phone:
        wanted = mapper.normalize("phone", phone)
        rows = doc.get("phone_nos") or []
        primary = next((r for r in rows if r.is_primary_phone), None)
        if not primary or mapper.normalize("phone", primary.phone) != wanted:
            ordered = [{"phone": phone, "is_primary_phone": 1, "is_primary_mobile_no": 1}]
            seen = {wanted}
            for row in rows:
                key = mapper.normalize("phone", row.phone)
                if row.phone and key not in seen:
                    ordered.append({"phone": row.phone, "is_primary_phone": 0, "is_primary_mobile_no": 0})
                    seen.add(key)
            doc.set("phone_nos", ordered)
            doc.phone = phone
            doc.mobile_no = phone
            changed = True

    return changed

# ---------------------------------------------------------------------------
# Address
# ---------------------------------------------------------------------------
ADDRESS_FILL_BLANKS = "Fill blanks only"
ADDRESS_KEEP_HISTORY = "Keep history"


def _address_policy(settings) -> str:
    """What to do when a form address disagrees with the one on file."""
    try:
        value = (settings or {}).get("address_policy")
    except AttributeError:
        value = getattr(settings, "address_policy", None)
    return ADDRESS_KEEP_HISTORY if value == ADDRESS_KEEP_HISTORY else ADDRESS_FILL_BLANKS


def _normalise(text) -> str:
    """Compare addresses the way a person would: ignore case and spacing."""
    return " ".join((text or "").lower().split())


def _find_reusable_address(values: dict, ghl_id: str):
    """An address already in the book for the same street, if there is one.

    The connection must not grow a second copy of a place that is already
    recorded: the address book is shared, and two records for one street make
    every later report wrong.
    """
    street = _normalise(values.get("address_line1"))
    if not street:
        return None
    pincode = (values.get("pincode") or "").strip()
    rows = frappe.db.sql(
        """select name, address_line1, ifnull(pincode,'') pin, ifnull(custom_ghl_contact_id,'') gid
           from `tabAddress`
           where ifnull(disabled,0)=0 and (ifnull(pincode,'')='' or %s='' or ifnull(pincode,'')=%s)""",
        (pincode, pincode),
        as_dict=True,
    )
    best = None
    for row in rows:
        if _normalise(row["address_line1"]) != street:
            continue
        if row["gid"] and row["gid"] != ghl_id:
            continue  # belongs to another GoHighLevel contact
        if row["gid"] == ghl_id:
            continue  # a previous record of this same contact
        best = row["name"]
        if not row["gid"]:
            break  # prefer one nobody has claimed
    return best


def _link_address(address_name: str, contact_doc, ghl_id: str) -> None:
    """Point the contact at an existing address, without disturbing others."""
    address = frappe.get_doc("Address", address_name)
    if not any(
        link.link_doctype == "Contact" and link.link_name == contact_doc.name
        for link in address.links
    ):
        address.append("links", {"link_doctype": "Contact", "link_name": contact_doc.name})
    shared = frappe.db.count("Contact", {"address": address_name, "name": ["!=", contact_doc.name]})
    if not address.custom_ghl_contact_id and not shared:
        address.custom_ghl_contact_id = ghl_id
    address.flags.ignore_ghl_sync = True
    address.save(ignore_permissions=True)


def _ensure_address(contact_doc, ghl_id: str, address_values: dict, policy: str = ADDRESS_FILL_BLANKS):
    """Keep the address a contact gave us, without ever losing an older one.

    A form address is a new fact, not a correction: when it differs from the
    one on file the ERP keeps the old record (marked disabled, i.e. archived)
    and links a fresh Address to the contact. Nothing is deleted, and an
    address someone typed in the ERP is never touched.
    """
    if not address_values.get("address_line1"):
        return None
    if not any(address_values.get(field) for field in ADDRESS_SHARED):
        return None

    values = {
        "address_line1": address_values.get("address_line1"),
        "city": address_values.get("city"),
        "state": address_values.get("state"),
        "pincode": address_values.get("pincode"),
    }
    country = _country_name(address_values.get("country_code"))
    if country:
        values["country"] = country
    values = {k: v for k, v in values.items() if v not in (None, "")}

    try:
        current_name = frappe.db.get_value("Address", {"custom_ghl_contact_id": ghl_id}, "name")

        if current_name:
            current = frappe.get_doc("Address", current_name)
            # Same street means the same place: fill whatever detail is missing
            # on it rather than adding a record for a corrected city spelling.
            same_place = _normalise(values.get("address_line1")) == _normalise(
                current.get("address_line1")
            )
            if same_place:
                gaps = {k: v for k, v in values.items() if v and not current.get(k)}
                if gaps:
                    current.flags.ignore_ghl_sync = True
                    current.update(gaps)
                    current.save(ignore_permissions=True)
                return current.name

            if policy != ADDRESS_KEEP_HISTORY:
                # Fill-blanks mode: the contact keeps the address on file.
                return current.name

            # A different street: keep the old record and add the new one.
            # Unless a Customer uses it — then it is a billing address that
            # belongs to someone else's paperwork, so it stays as it is.
            used_elsewhere = frappe.db.exists(
                "Dynamic Link",
                {
                    "parenttype": "Address",
                    "parent": current.name,
                    "link_doctype": ["!=", "Contact"],
                },
            )
            if not used_elsewhere and not current.disabled:
                current.flags.ignore_ghl_sync = True
                current.disabled = 1
                current.is_primary_address = 0
                current.custom_ghl_contact_id = None
                title = current.address_title or ""
                if "(archived)" not in title:
                    current.address_title = (title + " (archived)").strip()[:140]
                current.save(ignore_permissions=True)

        reused = _find_reusable_address(values, ghl_id)
        if reused:
            _link_address(reused, contact_doc, ghl_id)
            return reused

        address = frappe.new_doc("Address")
        address.flags.ignore_ghl_sync = True
        address.update(values)
        address.custom_ghl_contact_id = ghl_id
        address.address_title = (contact_doc.get("full_name") or ghl_id)[:120]
        address.address_type = values.get("address_type") or "Billing"
        address.is_primary_address = 1
        if contact_doc:
            address.append("links", {"link_doctype": "Contact", "link_name": contact_doc.name})
        address.insert(ignore_permissions=True)
        return address.name
    except Exception as exc:
        sync_log.log(
            "Inbound",
            "Failed",
            "Address",
            ghl_contact_id=ghl_id,
            contact=contact_doc.name if contact_doc else None,
            message=f"Address save failed: {exc}",
            payload=values,
        )
        return None

# ---------------------------------------------------------------------------
# Inbound: GoHighLevel -> Frappe
# ---------------------------------------------------------------------------
def upsert_from_ghl(contact: dict, location_id: str | None = None, event: str = "", quiet: bool = False) -> dict:
    """Create or update the Frappe Contact that mirrors a GHL contact."""
    ghl_id = (contact or {}).get("id")
    if not ghl_id:
        return {"status": "skipped", "reason": "missing contact id"}

    location_id = location_id or contact.get("locationId")
    settings = get_settings(location_id, require_enabled=False)
    if not settings:
        sync_log.log(
            "Inbound", "Skipped", event, ghl_id, None,
            f"Location {location_id} is not configured", contact,
        )
        return {"status": "skipped", "reason": "location not configured"}

    if not allows_inbound(settings):
        return {"status": "skipped", "reason": "inbound disabled by sync direction"}

    policy = _policy(settings)
    incoming = mapper.ghl_to_contact(contact)
    incoming_address = mapper.ghl_to_address(contact)
    incoming_dt = mapper.parse_ghl_datetime(contact.get("dateUpdated"))

    if not any(incoming.get(field) for field in SHARED_FIELDS) and not incoming_address:
        # Nothing but an id arrived. Writing now would erase what we already
        # know about this contact, so treat it as a no-op instead.
        sync_log.log("Inbound", "Skipped", event, ghl_id, None, "Payload carried no field values", contact)
        return {"status": "skipped", "reason": "empty payload"}

    name = frappe.db.get_value("Contact", {"custom_gohighlevel_contact_id": ghl_id}, "name")

    if not name:
        return _create_contact(ghl_id, location_id, policy, incoming, incoming_address, event, quiet, contact)

    doc = frappe.get_doc("Contact", name)

    # Echo suppression: if what GHL tells us is exactly what we last sent,
    # there is nothing to do and we must not write (that write would echo back).
    incoming_view = {field: incoming.get(field) for field in CONTACT_SHARED}
    incoming_view.update(incoming_address)
    stored_hash = doc.get("custom_ghl_sync_hash")
    if stored_hash and stored_hash == _canonical_hash(incoming_view):
        if not quiet:
            sync_log.log("Inbound", "Skipped", event, ghl_id, name, "Unchanged (echo of our own write)")
        return {"status": "skipped", "reason": "echo"}

    local = _local_shared(doc)
    # Not doc.modified: our own sync writes move that timestamp, which would make
    # every GoHighLevel change look older than the ERP copy and be dropped.
    local_edit = doc.get("custom_ghl_erp_edited_at")
    local_dt = _local_to_utc(local_edit) if local_edit else None
    to_write, conflicts = mapper.resolve_conflicts(local, incoming_view, local_dt, incoming_dt, policy)

    contact_values = {k: v for k, v in to_write.items() if k in CONTACT_SHARED}
    address_values = {k: v for k, v in to_write.items() if k in ADDRESS_SHARED}

    # Fields that are not shared are always taken from GHL (marketing data).
    for field, value in incoming.items():
        if field not in SHARED_FIELDS:
            contact_values[field] = value

    doc.flags.ignore_ghl_sync = True
    if contact_values:
        doc.update(contact_values)

    # A contact restored from a site that ran the previous version still points
    # at a location id that no longer exists (or at a placeholder created at
    # install time). GHL just told us where it really belongs, so take that.
    relinked = doc.get("custom_custom_gohighlevel_locationid") != location_id
    if relinked:
        doc.custom_custom_gohighlevel_locationid = location_id
    origin_missing = not doc.get("custom_ghl_sync_origin")
    if origin_missing:
        doc.custom_ghl_sync_origin = "GHL"

    channels_changed = _sync_channels(doc, contact)
    changed = False
    if contact_values or channels_changed or relinked or origin_missing:
        doc.save(ignore_permissions=True)
        changed = True

    merged_address = {field: local.get(field) for field in ADDRESS_SHARED}
    merged_address.update(address_values)
    address_name = _ensure_address(doc, ghl_id, merged_address, policy=_address_policy(settings))
    if address_name and doc.get("address") != address_name:
        frappe.db.set_value("Contact", doc.name, "address", address_name)
        doc.address = address_name
        changed = True

    if changed:
        frappe.db.set_value(
            "Contact",
            doc.name,
            "custom_ghl_sync_hash",
            _canonical_hash({**{f: doc.get(f) for f in CONTACT_SHARED}, **_address_values(doc)}),
            update_modified=False,
        )

    conflicts_kept = [
        c for c in conflicts
        if c["winner"] == "Frappe"
        and not (c["field"] in ADDRESS_SHARED and not doc.get("address"))
    ]
    if conflicts_kept:
        sync_log.log(
            "Inbound", "Conflict", event, ghl_id, doc.name,
            "; ".join(f"{c['field']}: kept {c['local']!r} over {c['incoming']!r}" for c in conflicts_kept),
            conflicts_kept,
        )
    elif changed and not quiet:
        sync_log.log("Inbound", "Success", event or "ContactUpdate", ghl_id, doc.name, "Contact updated")

    return {
        "status": "updated" if changed else "unchanged",
        "name": doc.name,
        "conflicts": conflicts,
    }


def _create_contact(ghl_id, location_id, policy, incoming, incoming_address, event, quiet, contact=None) -> dict:
    values = dict(incoming)
    values["custom_custom_gohighlevel_locationid"] = location_id
    # Provenance: this record exists because GoHighLevel has it. Deleting the
    # location may remove it; a record created here may not.
    values["custom_ghl_sync_origin"] = "GHL"
    if not values.get("first_name") and not values.get("last_name"):
        first, last = _split_name(values.get("full_name"))
        values.setdefault("first_name", first)
        if last:
            values.setdefault("last_name", last)

    doc = frappe.new_doc("Contact")
    doc.flags.ignore_ghl_sync = True
    doc.update({k: v for k, v in values.items() if v not in (None, "")})
    _sync_channels(doc, contact or {})
    try:
        doc.insert(ignore_permissions=True)
    except Exception as exc:
        # A concurrent pull may have inserted this contact between our lookup
        # and this insert. Re-read it and continue as an update instead of
        # recording a duplicate key error.
        frappe.db.rollback()
        existing = frappe.db.get_value("Contact", {"custom_gohighlevel_contact_id": ghl_id}, "name")
        if not existing:
            sync_log.log("Inbound", "Failed", event, ghl_id, None,
                         f"Contact insert failed: {exc}", incoming, location_id=location_id)
            raise
        doc = frappe.get_doc("Contact", existing)
        doc.flags.ignore_ghl_sync = True
        doc.update({k: v for k, v in values.items() if v not in (None, "")})
        _sync_channels(doc, contact or {})
        doc.save(ignore_permissions=True)

    address_name = _ensure_address(doc, ghl_id, incoming_address, policy=_address_policy(settings))
    if address_name:
        frappe.db.set_value("Contact", doc.name, "address", address_name)
        doc.address = address_name

    frappe.db.set_value(
        "Contact",
        doc.name,
        "custom_ghl_sync_hash",
        _canonical_hash({**{f: doc.get(f) for f in CONTACT_SHARED}, **_address_values(doc)}),
        update_modified=False,
    )

    if not quiet:
        sync_log.log("Inbound", "Success", event or "ContactCreate", ghl_id, doc.name, "Contact created")
    return {"status": "created", "name": doc.name}


def mark_deleted(ghl_id: str, location_id: str | None = None, event: str = "ContactDelete") -> dict:
    """Soft delete, mirroring GoHighLevel's own 60 day restore window."""
    name = frappe.db.get_value("Contact", {"custom_gohighlevel_contact_id": ghl_id}, "name")
    if not name:
        sync_log.log("Inbound", "Skipped", event, ghl_id, None, "Contact not found locally")
        return {"status": "skipped", "reason": "not found"}

    frappe.db.set_value(
        "Contact",
        name,
        {
            "custom_ghl_deleted": 1,
            "custom_ghl_deleted_on": frappe.utils.now_datetime(),
        },
        update_modified=False,
    )
    sync_log.log("Inbound", "Success", event, ghl_id, name, "Marked as deleted in GoHighLevel")
    return {"status": "deleted", "name": name}


# ---------------------------------------------------------------------------
# Outbound: Frappe -> GoHighLevel
# ---------------------------------------------------------------------------
def push_contact(docname: str) -> dict:
    """Push one Contact to GoHighLevel. Safe to call twice (idempotent)."""
    if not frappe.db.exists("Contact", docname):
        # Created and deleted again before the queue picked the job up.
        return {"status": "skipped", "reason": "document no longer exists"}
    doc = frappe.get_doc("Contact", docname)

    if doc.flags.get("ignore_ghl_sync") or frappe.flags.get("ignore_ghl_sync"):
        return {"status": "skipped", "reason": "originated from GoHighLevel"}
    if doc.get("custom_ghl_deleted"):
        return {"status": "skipped", "reason": "deleted in GoHighLevel"}

    location_id = doc.get("custom_custom_gohighlevel_locationid")
    if not location_id:
        return {"status": "skipped", "reason": "contact not linked to a location"}

    settings = get_settings(location_id)
    if not settings:
        sync_log.log("Outbound", "Skipped", "ContactUpdate", doc.get("custom_gohighlevel_contact_id"),
                     docname, f"Location {location_id} disabled or missing")
        return {"status": "skipped", "reason": "location disabled"}
    if not allows_outbound(settings):
        return {"status": "skipped", "reason": "outbound disabled by sync direction"}

    payload = mapper.contact_to_ghl(doc.as_dict(), _address_dict(doc))
    if not payload:
        return {"status": "skipped", "reason": "nothing to send"}

    ghl_id = doc.get("custom_gohighlevel_contact_id")
    current_hash = _canonical_hash({**{f: doc.get(f) for f in CONTACT_SHARED}, **_address_values(doc)})

    # Saving a record that only touched fields GoHighLevel does not own (a
    # customer link, a status) must not produce an API call.
    if ghl_id and doc.get("custom_ghl_sync_hash") == current_hash:
        return {"status": "skipped", "reason": "nothing changed"}

    client = client_for(location_id)

    try:
        if ghl_id:
            result = client.update_contact(ghl_id, payload)
        else:
            result = client.create_contact({**payload, "locationId": location_id})
            ghl_id = result.get("id")
            if ghl_id:
                # Provenance: this record was created here and only borrowed a
                # GHL id. Deleting the location must not delete it.
                if not doc.get("custom_ghl_sync_origin"):
                    frappe.db.set_value("Contact", docname, "custom_ghl_sync_origin", "ERP")
                frappe.db.set_value("Contact", docname, "custom_gohighlevel_contact_id", ghl_id,
                                    update_modified=False)
    except GHLAPIError as exc:
        if ghl_id and exc.status == 404:
            # The contact was deleted or merged in GoHighLevel. Retrying forever
            # helps nobody: mark it and say so once.
            frappe.db.set_value(
                "Contact",
                docname,
                {"custom_ghl_deleted": 1, "custom_ghl_deleted_on": frappe.utils.now_datetime()},
                update_modified=False,
            )
            sync_log.log("Outbound", "Failed", "ContactUpdate", ghl_id, docname,
                         "No longer exists in GoHighLevel (deleted or merged there); "
                         "marked as deleted here. Re-link it if it should still sync.", payload)
            return {"status": "skipped", "reason": "gone upstream"}
        sync_log.log("Outbound", "Failed", "ContactUpdate", ghl_id, docname, str(exc), payload)
        raise

    frappe.db.set_value("Contact", docname, "custom_ghl_sync_hash", current_hash,
                        update_modified=False)
    sync_log.log("Outbound", "Success", "ContactUpdate", ghl_id, docname, "Pushed to GoHighLevel", payload)
    return {"status": "pushed", "ghl_id": ghl_id}


def delete_in_ghl(docname: str) -> dict:
    """Mirror a Frappe delete into GoHighLevel (GHL itself only soft deletes)."""
    doc = frappe.get_doc("Contact", docname)
    ghl_id = doc.get("custom_gohighlevel_contact_id")
    location_id = doc.get("custom_custom_gohighlevel_locationid")

    if doc.flags.get("ignore_ghl_sync") or not ghl_id or not location_id:
        return {"status": "skipped", "reason": "not linked"}
    return delete_by_id(ghl_id, location_id, docname)


def delete_by_id(ghl_id: str, location_id: str, docname: str | None = None) -> dict:
    """Delete a GHL contact by id. 404 means "already gone" and is not an error."""
    try:
        client = client_for(location_id)
    except GHLAPIError as exc:
        sync_log.log("Outbound", "Failed", "ContactDelete", ghl_id, docname,
                     f"Cannot delete: {exc}", location_id=location_id)
        raise
    try:
        client.delete_contact(ghl_id)
    except GHLAPIError as exc:
        if exc.status != 404:
            sync_log.log("Outbound", "Failed", "ContactDelete", ghl_id, docname, str(exc))
            raise
    sync_log.log("Outbound", "Success", "ContactDelete", ghl_id, docname, "Deleted in GoHighLevel")
    return {"status": "deleted", "ghl_id": ghl_id}


def _address_dict(doc) -> dict | None:
    if not doc.get("address"):
        return None
    row = frappe.db.get_value(
        "Address", doc.get("address"),
        ["address_line1", "city", "state", "pincode", "country"], as_dict=True,
    )
    if not row:
        return None
    country_code = None
    if row.country:
        country_code = frappe.db.get_value("Country", row.country, "code") or row.country
    return {
        "address_line1": row.address_line1,
        "city": row.city,
        "state": row.state,
        "pincode": row.pincode,
        "country_code": country_code,
    }


# ---------------------------------------------------------------------------
# Bulk pull
# ---------------------------------------------------------------------------
def pull_location(location_id: str, event: str = "ScheduledPull", limit: int | None = None) -> dict:
    settings = get_settings(location_id)
    if not settings:
        return {"status": "skipped", "reason": "location disabled"}
    if not allows_inbound(settings):
        return {"status": "skipped", "reason": "inbound disabled by sync direction"}

    # One pull per location at a time. Two concurrent runs insert the same
    # contacts and fight over the same primary keys.
    lock_key = f"gohighlevel_pull:{location_id}"
    cache = frappe.cache()
        # 15 minutes, not an hour: a restart in the middle of a pull leaves the lock
    # behind, and an hour of "already running" is a long time to wait out.
    if not cache.set(lock_key, "1", ex=900, nx=True):
        sync_log.log("Inbound", "Skipped", event, None, None,
                     "A pull for this location is already running", location_id=location_id)
        return {"status": "skipped", "reason": "already running"}

    try:
        return _pull_location(location_id, settings, event, limit)
    finally:
        cache.delete_value(lock_key)


def _pull_location(location_id: str, settings: dict, event: str, limit: int | None) -> dict:

    client = client_for(location_id)
    created = updated = skipped = failed = 0

    try:
        contacts = client.iter_contacts(location_id)
    except Exception as exc:
        sync_log.log(
            "Inbound", "Failed", event, None, None,
            f"Cannot list contacts: {type(exc).__name__}: {exc}",
            location_id=location_id,
        )
        raise

    for index, contact in enumerate(contacts):
        if limit and index >= limit:
            break

        # The list endpoint lower-cases names and drops fields it considers
        # optional, while the detail endpoint returns them as the user typed
        # them. For a contact we have never seen, pay for one extra request so
        # the record is born correct instead of being patched forever.
        if not frappe.db.exists("Contact", {"custom_gohighlevel_contact_id": contact.get("id")}):
            try:
                detail = client.get_contact(contact.get("id"))
                contact = detail.get("contact", detail) if isinstance(detail, dict) else contact
            except Exception:
                pass  # fall back to the list payload; the pull must not stop

        try:
            result = upsert_from_ghl(contact, location_id, event=event, quiet=True)
            status = result.get("status")
            if status == "created":
                created += 1
            elif status == "updated":
                updated += 1
            else:
                skipped += 1
        except Exception as exc:
            failed += 1
            sync_log.log("Inbound", "Failed", event, contact.get("id"), None, str(exc), contact,
                         location_id=location_id)

        # Commit in batches: one 6,500 document transaction would hold locks for
        # the whole run and lose everything on a single late failure.
        if index % COMMIT_EVERY == COMMIT_EVERY - 1:
            frappe.db.commit()

    frappe.db.set_value(SETTINGS_DOCTYPE, settings["name"], "last_sync_at", frappe.utils.now_datetime(),
                        update_modified=False)
    summary = {"location_id": location_id, "created": created, "updated": updated,
               "skipped": skipped, "failed": failed}
    sync_log.log("Inbound", "Success" if not failed else "Failed", event, None, None, str(summary),
                 summary, location_id=location_id)
    frappe.db.commit()
    return summary


# ---------------------------------------------------------------------------
# Deletions that never arrive as an event
# ---------------------------------------------------------------------------
def reconcile_deletions(location_id: str) -> dict:
    """Archive contacts that vanished from GoHighLevel.

    GoHighLevel's workflow triggers cover created and changed, not deleted, so a
    deletion never reaches us as a webhook. A full id sweep does reveal it: an id
    we had and no longer see has been deleted. Several guards keep a failed sweep
    from being mistaken for a mass deletion.
    """
    settings = get_settings(location_id)
    if not settings:
        return {"status": "skipped", "reason": "location disabled"}
    if not allows_inbound(settings):
        return {"status": "skipped", "reason": "inbound disabled"}

    # Never sweep while a pull is running: the pull is writing the very records
    # this comparison would judge, and half-written state looks like deletion.
    lock_key = f"gohighlevel_pull:{location_id}"
    if frappe.cache().get_value(lock_key):
        return {"status": "skipped", "reason": "a pull is running"}

    client = client_for(location_id)
    remote = set()
    for contact in client.iter_contacts(location_id):
        contact_id = (contact or {}).get("id")
        if contact_id:
            remote.add(contact_id)

    local = [
        gid
        for gid in frappe.get_all(
            "Contact",
            filters={
                "custom_custom_gohighlevel_locationid": location_id,
                "custom_ghl_deleted": 0,
            },
            pluck="custom_gohighlevel_contact_id",
            limit=0,
        )
        if gid
    ]
    if not local:
        return {"status": "skipped", "reason": "no local contacts"}

    # If the sweep returned far fewer records than we hold, pagination broke.
    # Archiving on that basis would delete the whole mirror.
    if len(remote) < len(local) * 0.9:
        sync_log.log(
            "Inbound", "Skipped", "ReconcileDeletions", None, None,
            f"Sweep returned {len(remote)} contacts against {len(local)} local records. "
            "Treated as an incomplete sweep, nothing archived.",
            location_id=location_id,
        )
        return {"status": "skipped", "reason": "incomplete sweep"}

    missing = [gid for gid in local if gid not in remote]
    if not missing:
        return {"status": "ok", "deleted": 0}

    limit = max(BULK_DELETE_LIMIT, int(len(local) * 0.02))
    if len(missing) > limit:
        sync_log.log(
            "Inbound", "Skipped", "ReconcileDeletions", None, None,
            f"{len(missing)} contacts disappeared at once (limit for this location: {limit}). "
            "Nothing archived; check the location by hand.",
            location_id=location_id,
        )
        return {"status": "skipped", "reason": "too many at once", "missing": len(missing)}

    for gid in missing:
        mark_deleted(gid, location_id, event="ReconcileDeletions")

    sync_log.log(
        "Inbound", "Success", "ReconcileDeletions", None, None,
        f"Archived {len(missing)} contacts that no longer exist in GoHighLevel",
        location_id=location_id,
    )
    return {"status": "ok", "deleted": len(missing)}


def reconcile_all_deletions() -> None:
    for row in frappe.get_all(SETTINGS_DOCTYPE, filters={"enabled": 1}, fields=["location_id"], limit=0):
        try:
            reconcile_deletions(row["location_id"])
            frappe.db.commit()
        except Exception as exc:
            frappe.logger("gohighlevel").error("Deletion reconcile failed for %s: %s", row["location_id"], exc)


def prune_sync_log(days: int = 90) -> int:
    """Delete sync log rows older than `days`. Runs weekly."""
    cutoff = frappe.utils.add_days(frappe.utils.now_datetime(), -days)
    removed = frappe.db.count("GoHighLevel Sync Log", {"creation": ["<", cutoff]})
    if removed:
        frappe.db.delete("GoHighLevel Sync Log", {"creation": ["<", cutoff]})
        frappe.db.commit()
    return removed


def pull_all() -> list:
    results = []
    for row in frappe.get_all(SETTINGS_DOCTYPE, filters={"enabled": 1}, fields=["location_id"]):
        try:
            results.append(pull_location(row["location_id"]))
        except Exception as exc:
            sync_log.log("Inbound", "Failed", "ScheduledPull", None, None, f"{row['location_id']}: {exc}")
            results.append({"location_id": row["location_id"], "error": str(exc)})
    return results
