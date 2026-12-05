"""Pure mapping logic between GoHighLevel contacts and Frappe Contact/Address.

This module deliberately imports nothing from Frappe so that it can be unit
tested without a site. Anything that needs the database lives in service.py.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from .constants import (
    ADDRESS_TO_GHL,
    CONTACT_TO_GHL,
    DEFAULT_CONFLICT_POLICY,
    GHL_TO_ADDRESS,
    GHL_TO_CONTACT,
    SHARED_FIELDS,
)

PHONE_ALLOWED = re.compile(r"[^\d+]")


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------
def normalize(field: str, value):
    """Normalise a field value so that cosmetic differences do not count as a
    change (and therefore do not trigger a sync round trip)."""
    if value is None:
        return ""
    if field in ("email_id", "email"):
        return str(value).strip().lower()
    if field in ("first_name", "last_name", "full_name"):
        # GoHighLevel spells the same name differently in its list and detail
        # endpoints ("david" vs "David"). Case is not a change.
        return " ".join(str(value).split()).casefold()
    if field in ("phone",):
        # Keep digits only: "+1 (250) 555-0100" and "12505550100" are the same number.
        return PHONE_ALLOWED.sub("", str(value)).lstrip("+")
    if field in ("country_code",):
        return str(value).strip().upper()
    if field in ("pincode",):
        return str(value).strip().upper().replace(" ", "")
    if isinstance(value, str):
        return " ".join(value.split())
    return value


def values_equal(field: str, left, right) -> bool:
    return normalize(field, left) == normalize(field, right)


# ---------------------------------------------------------------------------
# GoHighLevel -> Frappe
# ---------------------------------------------------------------------------
def split_full_name(first_name, last_name, full_name) -> tuple[str, str]:
    """Clean up GoHighLevel name fields.

    GHL frequently stores the whole name in ``lastName`` (or sends only a
    ``contactName``), which produces contacts like
    ``first="Heidi" last="Heidi Smith"``. Collapse that back to
    ``first="Heidi" last="Smith"``.
    """
    first = " ".join((first_name or "").split())
    last = " ".join((last_name or "").split())
    full = " ".join((full_name or "").split())

    if last and first and last.lower().startswith(first.lower() + " "):
        last = last[len(first) :].strip()

    if not last and full:
        rest = full
        if first and rest.lower().startswith(first.lower()):
            rest = rest[len(first) :].strip()
        last = rest

    return first, last


def _collect_emails(contact: dict) -> list:
    emails = []
    primary = normalize("email_id", contact.get("email"))
    if primary:
        emails.append(primary)
    for item in contact.get("additionalEmails") or []:
        candidate = normalize("email_id", (item or {}).get("email"))
        if candidate and candidate not in emails:
            emails.append(candidate)
    return emails


def ghl_to_contact(contact: dict) -> dict:
    """Map a GHL contact payload onto Frappe Contact values."""
    if not contact:
        return {}
    values = {}
    for ghl_key, frappe_key in GHL_TO_CONTACT.items():
        if ghl_key in contact:
            values[frappe_key] = contact.get(ghl_key)

    if not values.get("full_name"):
        parts = [contact.get("firstName"), contact.get("lastName")]
        values["full_name"] = " ".join(p for p in parts if p) or None

    first, last = split_full_name(
        values.get("first_name"), values.get("last_name"), values.get("full_name")
    )
    if first:
        values["first_name"] = first
    if last:
        values["last_name"] = last

    # Contact.image exists in Frappe and accepts a URL, so the avatar is kept.
    if contact.get("profilePhoto"):
        values["image"] = contact.get("profilePhoto")

    # Marketing metadata: stored read-only, never sent back to GoHighLevel.
    tags = contact.get("tags") or []
    if isinstance(tags, list):
        joined = ", ".join(str(tag).strip() for tag in tags if str(tag).strip())
        if joined:
            values["custom_ghl_tags"] = joined
    if contact.get("source"):
        values["custom_ghl_source"] = str(contact["source"]).strip()

    if contact.get("id"):
        values["custom_gohighlevel_contact_id"] = contact.get("id")
    if contact.get("locationId"):
        values["custom_custom_gohighlevel_locationid"] = contact.get("locationId")

    # Drop None so we never blank out a local value we already have.
    return {k: v for k, v in values.items() if v not in (None, "")}


def ghl_to_address(contact: dict) -> dict:
    """Map the address portion of a GHL contact onto Frappe Address values."""
    if not contact:
        return {}
    values = {}
    for ghl_key, frappe_key in GHL_TO_ADDRESS.items():
        value = contact.get(ghl_key)
        if value not in (None, ""):
            values[frappe_key] = value
    country = contact.get("country")
    if country:
        values["country_code"] = normalize("country_code", country)
    if contact.get("id"):
        values["custom_ghl_contact_id"] = contact.get("id")
    return values


# ---------------------------------------------------------------------------
# Frappe -> GoHighLevel
# ---------------------------------------------------------------------------
def contact_to_ghl(contact: dict, address: dict | None = None) -> dict:
    """Build the payload we send to GoHighLevel.

    Only fields that exist locally and are non-empty are included: GHL treats a
    missing key as "leave unchanged", while an empty string erases the value.
    """
    payload = {}
    for frappe_key, ghl_key in CONTACT_TO_GHL.items():
        value = contact.get(frappe_key)
        if isinstance(value, str):
            value = value.strip()
        if value:
            payload[ghl_key] = value

    if address:
        for frappe_key, ghl_key in ADDRESS_TO_GHL.items():
            value = address.get(frappe_key)
            if isinstance(value, str):
                value = value.strip()
            if value:
                payload[ghl_key] = value
        country = address.get("country_code")
        if country:
            payload["country"] = normalize("country_code", country)
    return payload


# ---------------------------------------------------------------------------
# Hashing (echo suppression)
# ---------------------------------------------------------------------------
def payload_hash(payload: dict) -> str:
    """Stable fingerprint of a payload, used to recognise our own echo."""
    normalised = {str(k): normalize(str(k), v) for k, v in (payload or {}).items()}
    blob = json.dumps(normalised, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]


# ---------------------------------------------------------------------------
# Timestamps
# ---------------------------------------------------------------------------
def parse_ghl_datetime(value) -> datetime | None:
    """Parse a GHL ISO-8601 timestamp into an aware UTC datetime."""
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Conflict resolution
# ---------------------------------------------------------------------------
def resolve_conflicts(
    local: dict,
    incoming: dict,
    local_modified,
    incoming_modified,
    policy: str = DEFAULT_CONFLICT_POLICY,
) -> tuple[dict, list]:
    """Decide which of the shared fields the incoming update may overwrite.

    ``local_modified`` and ``incoming_modified`` must be timezone aware UTC
    datetimes (or None). Returns ``(values_to_write, conflicts)`` where each
    conflict is a dict describing field, local value, incoming value and the
    winner, so it can be written to the sync log.
    """
    to_write: dict = {}
    conflicts: list = []

    for field in SHARED_FIELDS:
        if field not in incoming:
            continue
        old = local.get(field)
        new = incoming.get(field)

        # GoHighLevel omits fields it has no value for, and its list endpoint
        # returns fewer fields than its detail endpoint. An absent value is
        # silence, not an instruction to erase what we already have: without
        # this guard a partial payload blanks a contact.
        if not normalize(field, new):
            continue

        if values_equal(field, old, new):
            continue

        # An empty local value is a gap, not an opinion: filling it never
        # overwrites anything, so it is allowed regardless of the policy.
        if not normalize(field, old) and normalize(field, new):
            to_write[field] = new
            conflicts.append({"field": field, "local": old, "incoming": new,
                              "winner": "GHL", "reason": "local empty"})
            continue

        if policy == "GHL wins":
            winner = "GHL"
        elif policy == "Frappe wins":
            winner = "Frappe"
        else:  # Latest wins, with GHL breaking ties
            if incoming_modified and local_modified:
                winner = "GHL" if incoming_modified >= local_modified else "Frappe"
            else:
                # Timestamps missing on one side: treat it as a tie, and ties
                # go to GHL because an inbound webhook is an explicit change.
                winner = "GHL"

        if winner == "GHL":
            to_write[field] = new

        conflicts.append(
            {
                "field": field,
                "local": old,
                "incoming": new,
                "winner": winner,
            }
        )

    return to_write, conflicts
