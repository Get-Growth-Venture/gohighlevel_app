"""Installation helpers: create the custom fields the connector relies on."""

from __future__ import annotations

import frappe

from .constants import MODULE
from .setup_guide import SETUP_PAGE_HTML

CONTACT_FIELDS = [
    {
        "fieldname": "custom_gohighlevel_contact_id",
        "label": "GoHighLevel Contact ID",
        "fieldtype": "Data",
        "read_only": 1,
        "no_copy": 1,
        "search_index": 1,
        "insert_after": "email_id",
        "description": "Identifier of this contact in GoHighLevel. Managed by the connector.",
    },
    {
        "fieldname": "custom_custom_gohighlevel_locationid",
        "label": "GoHighLevel Location",
        "fieldtype": "Link",
        "options": "GoHighLevel Set",
        "no_copy": 1,
        "insert_after": "custom_gohighlevel_contact_id",
        "description": "Which GoHighLevel location this contact belongs to. Leave empty to keep the contact out of the sync.",
    },
    {
        "fieldname": "custom_ghl_sync_hash",
        "label": "GoHighLevel Sync Hash",
        "fieldtype": "Data",
        "hidden": 1,
        "read_only": 1,
        "no_copy": 1,
        "insert_after": "custom_custom_gohighlevel_locationid",
    },
    {
        "fieldname": "custom_ghl_sync_origin",
        "label": "GoHighLevel Sync Origin",
        "fieldtype": "Data",
        "hidden": 1,
        "read_only": 1,
        "no_copy": 1,
        "insert_after": "custom_ghl_sync_hash",
    },
    {
        "fieldname": "custom_ghl_deleted",
        "label": "Deleted in GoHighLevel",
        "fieldtype": "Check",
        "read_only": 1,
        "insert_after": "custom_ghl_sync_origin",
        "description": "Set when the contact was deleted in GoHighLevel. Kept for history, excluded from marketing.",
    },
    {
        "fieldname": "custom_ghl_deleted_on",
        "label": "Deleted in GoHighLevel On",
        "fieldtype": "Datetime",
        "read_only": 1,
        "insert_after": "custom_ghl_deleted",
    },
    {
        "fieldname": "custom_ghl_tags",
        "label": "GoHighLevel Tags",
        "fieldtype": "Data",
        "read_only": 1,
        "insert_after": "custom_ghl_deleted_on",
        "description": "Marketing tags copied from GoHighLevel, comma separated. Read only: they are managed in GoHighLevel.",
    },
    {
        "fieldname": "custom_ghl_source",
        "label": "GoHighLevel Source",
        "fieldtype": "Data",
        "read_only": 1,
        "insert_after": "custom_ghl_tags",
        "description": "Lead source recorded by GoHighLevel.",
    },
]

ADDRESS_FIELDS = [
    {
        "fieldname": "custom_ghl_contact_id",
        "label": "GoHighLevel Contact ID",
        "fieldtype": "Data",
        "hidden": 1,
        "read_only": 1,
        "no_copy": 1,
        "search_index": 1,
        "insert_after": "address_title",
    },
    {
        "fieldname": "locationid",
        "label": "GoHighLevel Location",
        "fieldtype": "Data",
        "hidden": 1,
        "read_only": 1,
        "no_copy": 1,
        "insert_after": "custom_ghl_contact_id",
    },
    {
        "fieldname": "custom_box",
        "label": "Synced from GoHighLevel",
        "fieldtype": "Check",
        "hidden": 1,
        "read_only": 1,
        "insert_after": "locationid",
    },
]


def _ensure_field(doctype: str, definition: dict) -> None:
    name = f"{doctype}-{definition['fieldname']}"
    if frappe.db.exists("Custom Field", name):
        return
    payload = dict(definition)
    payload.update({"doctype": "Custom Field", "dt": doctype, "module": MODULE})
    payload.setdefault("fieldname", definition["fieldname"])
    frappe.get_doc(payload).insert(ignore_permissions=True)


LEGACY_LOCATION_FIELD = "Contact-custom_custom_gohighlevel_locationid"
LEGACY_LOCATION_TARGET = "GoHighLevel_Set"
LOCATION_DOCTYPE = "GoHighLevel Set"


def repair_legacy_fields() -> None:
    """Point the existing Link field at the connector's DocType.

    Sites that ran the previous, abandoned version of this app still carry a
    ``custom_custom_gohighlevel_locationid`` field whose ``options`` point at a
    DocType named ``GoHighLevel_Set`` (underscore) that no longer exists. Left
    alone, the Contact form cannot resolve or save that field.
    """
    if not frappe.db.exists("Custom Field", LEGACY_LOCATION_FIELD):
        return
    current = frappe.db.get_value("Custom Field", LEGACY_LOCATION_FIELD, "options")
    if current and current != LOCATION_DOCTYPE:
        frappe.db.set_value("Custom Field", LEGACY_LOCATION_FIELD, "options", LOCATION_DOCTYPE)
        frappe.clear_cache(doctype="Contact")


def ensure_custom_fields() -> None:
    for definition in CONTACT_FIELDS:
        _ensure_field("Contact", definition)
    for definition in ADDRESS_FIELDS:
        _ensure_field("Address", definition)
    repair_legacy_fields()


SETUP_PAGE_ROUTE = "ghl-setup"
SETUP_PAGE_TITLE = "GoHighLevel real-time sync - setup guide"


def setup_page_html() -> str:
    return SETUP_PAGE_HTML


def ensure_setup_page() -> None:
    """Publish an in-app setup guide so a customer can wire GoHighLevel alone."""
    if frappe.db.exists("Web Page", {"route": SETUP_PAGE_ROUTE}):
        return
    try:
        frappe.get_doc(
            {
                "doctype": "Web Page",
                "title": SETUP_PAGE_TITLE,
                "route": SETUP_PAGE_ROUTE,
                "published": 1,
                "main_section_html": setup_page_html(),
            }
        ).insert(ignore_permissions=True)
    except Exception:
        frappe.log_error(
            title="gohighlevel_app: could not create setup page",
            message=frappe.get_traceback(),
        )


def after_install() -> None:
    ensure_custom_fields()
    ensure_setup_page()
    frappe.db.commit()

