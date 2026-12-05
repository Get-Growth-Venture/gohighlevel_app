"""Installation helpers: create the custom fields the connector relies on."""

from __future__ import annotations

import frappe

from .constants import MODULE
from .docs import GUIDE_DOCTYPE, GUIDE_LABEL, SCOPE_HTML, SETUP_TEMPLATE

CONTACT_FIELDS = [
    {
        "fieldname": "custom_gohighlevel_contact_id",
        "label": "GoHighLevel Contact ID",
        "fieldtype": "Data",
        "read_only": 1,
        "no_copy": 1,
        "unique": 1,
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
    """Create the field, or reuse one that is already there.

    Sites migrated from the previous version of this app already carry some of
    these fields under a different Custom Field name (``Address-custom_locationid``
    holds ``locationid``). Frappe refuses a second field with the same
    fieldname, so reuse what exists instead of creating a twin.
    """
    fieldname = definition["fieldname"]

    existing = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": fieldname}, "name")
    if existing:
        for prop in ("fieldtype", "options", "label"):
            if prop in definition and (frappe.db.get_value("Custom Field", existing, prop) or None) != definition[prop]:
                frappe.db.set_value("Custom Field", existing, prop, definition[prop])
        frappe.clear_cache(doctype=doctype)
        return

    if any(field.fieldname == fieldname for field in frappe.get_meta(doctype).fields):
        return  # a standard field already provides it

    payload = dict(definition)
    payload.update({"doctype": "Custom Field", "dt": doctype, "module": MODULE})
    payload.setdefault("fieldname", fieldname)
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



def adopt_orphan_locations() -> list:
    """Give old location ids a record so they stop failing validation.

    The previous app left ``custom_custom_gohighlevel_locationid`` values on
    contacts after it was uninstalled. Nothing points at them, so saving any
    contact (or creating a Custom Field) fails the link check. A disabled
    placeholder keeps the binding: connect that location later by filling in
    its token.
    """
    if not frappe.db.exists("DocType", LOCATION_DOCTYPE):
        return []
    values = [
        row[0]
        for row in frappe.db.sql(
            f"""select distinct `custom_custom_gohighlevel_locationid` from `tabContact`
                where ifnull(`custom_custom_gohighlevel_locationid`, '') != ''"""
        )
    ]
    created = []
    for value in values:
        if not value or frappe.db.exists(LOCATION_DOCTYPE, value):
            continue
        try:
            doc = frappe.get_doc(
                {
                    "doctype": LOCATION_DOCTYPE,
                    "location_id": value,
                    "location_name": f"Legacy location {value[:6]}",
                    "enabled": 0,
                }
            )
            doc.flags.ignore_ghl_sync = True
            doc.insert(ignore_permissions=True)
            created.append(value)
        except Exception:
            frappe.log_error(title="gohighlevel_app: adopt legacy location",
                             message=f"{value}\n{frappe.get_traceback()}")
    if created:
        frappe.db.commit()
    return created


def _create_field_safely(doctype: str, definition: dict) -> None:
    """One odd legacy field must never block the whole install."""
    try:
        _ensure_field(doctype, definition)
    except Exception:
        frappe.log_error(title=f"gohighlevel_app: field {doctype}.{definition['fieldname']}",
                         message=frappe.get_traceback())
        frappe.clear_messages()


def ensure_custom_fields() -> None:
    # Must run first: saving any Custom Field on Contact revalidates every
    # field on Contact, and the legacy link still points at a DocType that no
    # longer exists.
    repair_legacy_fields()
    adopt_orphan_locations()
    for definition in CONTACT_FIELDS:
        _create_field_safely("Contact", definition)
    for definition in ADDRESS_FIELDS:
        _create_field_safely("Address", definition)


def _guide_fields() -> list:
    """Fields for the guide page, with this site's own address baked in."""
    setup_html = SETUP_TEMPLATE.replace("%%SITE%%", frappe.local.site)
    return [
        {"fieldname": "tab_setup", "fieldtype": "Tab Break", "label": "Setup guide"},
        {"fieldname": "setup_html", "fieldtype": "HTML", "options": setup_html},
        {"fieldname": "tab_scope", "fieldtype": "Tab Break", "label": "What syncs"},
        {"fieldname": "scope_html", "fieldtype": "HTML", "options": SCOPE_HTML},
    ]


def ensure_guide_page() -> None:
    """Create a read-only page for the setup guide, next to the other pages.

    A custom Single DocType is the only way to add a first-class item to the
    module navigation without shipping a desk page and its JS bundle.
    """
    try:
        if frappe.db.exists("DocType", GUIDE_DOCTYPE):
            doc = frappe.get_doc("DocType", GUIDE_DOCTYPE)
        fields = _guide_fields()
        if frappe.db.exists("DocType", GUIDE_DOCTYPE):
            doc = frappe.get_doc("DocType", GUIDE_DOCTYPE)
            doc.set("fields", fields)
            doc.hide_toolbar = 1
            doc.track_changes = 0
            doc.save()
        else:
            frappe.get_doc(
                {
                    "doctype": "DocType",
                    "name": GUIDE_DOCTYPE,
                    "module": MODULE,
                    "custom": 1,
                    "issingle": 1,
                    "istable": 0,
                    "editable_grid": 1,
                    "allow_rename": 0,
                    "hide_toolbar": 1,
                    "track_changes": 0,
                    "engine": "InnoDB",
                    "fields": fields,
                    "permissions": [
                        {"role": "System Manager", "read": 1, "write": 1, "create": 1,
                         "delete": 1, "export": 1, "print": 1, "email": 1,
                         "share": 1, "report": 1}
                    ],
                }
            ).insert(ignore_permissions=True)

        workspace = frappe.db.get_value("Workspace", {"module": MODULE})
        if workspace:
            ws = frappe.get_doc("Workspace", workspace)
            if not any(row.link_to == GUIDE_DOCTYPE for row in ws.shortcuts):
                row = ws.append("shortcuts", {})
                row.type = "DocType"
                row.link_to = GUIDE_DOCTYPE
                row.label = GUIDE_LABEL
                row.idx = len(ws.shortcuts)
                ws.flags.ignore_mandatory = True
                ws.save(ignore_permissions=True)
        frappe.db.commit()
    except Exception:
        frappe.log_error(title="gohighlevel_app: guide page", message=frappe.get_traceback())



def ensure_workspace() -> None:
    """Put the app's three entry points in the left sidebar.

    A desk sidebar lists a workspace's ``links``; ``shortcuts`` render as cards
    on the workspace page. Frappe validates a Workspace harder than the old app
    did (``type`` is required, and assigning child rows by dict fails), so the
    rows are written directly.
    """
    if not frappe.db.exists("DocType", "Workspace"):
        return
    name = "gohighlevel"
    if not frappe.db.exists("Workspace", name):
        return
    frappe.db.set_value("Workspace", name, "type", "Workspace")
    rows = [
        ("Card Break", "GoHighLevel", None, None),
        ("Link", "地点", "DocType", LOCATION_DOCTYPE),
        ("Link", "同步日志", "DocType", "GoHighLevel Sync Log"),
        ("Link", "使用指南", "DocType", GUIDE_DOCTYPE),
    ]
    frappe.db.sql("delete from `tabWorkspace Link` where parent = %s", (name,))
    for index, (row_type, label, link_type, link_to) in enumerate(rows):
        frappe.db.sql(
            """insert into `tabWorkspace Link`
               (name, creation, modified, owner, modified_by, docstatus, idx, type, label,
                link_type, link_to, hidden, onboard, link_count, parent, parentfield, parenttype)
               values (%s, now(), now(), 'Administrator', 'Administrator', 0, %s, %s, %s,
                       %s, %s, 0, 0, 0, %s, 'links', 'Workspace')""",
            (frappe.generate_hash(length=10), index, row_type, label,
             link_type or "", link_to or "", name),
        )
    frappe.db.commit()
    frappe.clear_cache()


def after_install() -> None:
    ensure_custom_fields()
    ensure_guide_page()
    ensure_workspace()
    frappe.db.commit()

