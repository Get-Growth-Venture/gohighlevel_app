"""Installation helpers: create the custom fields the connector relies on."""

from __future__ import annotations

import frappe

from .constants import APP_NAME, MODULE
from .docs import guide_html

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
        "fieldname": "custom_ghl_erp_edited_at",
        "label": "Last Edited In This ERP",
        "fieldtype": "Datetime",
        "hidden": 1,
        "read_only": 1,
        "no_copy": 1,
        "insert_after": "custom_ghl_sync_hash",
        "description": "Set when a person edits this contact here. Sync writes do not touch it, so a later GoHighLevel change is not mistaken for an older one.",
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


GUIDE_DOCTYPE = "Setup Guide"


def ensure_guide_page() -> None:
    """Create or refresh the guide page.

    A Single DocType named without spaces keeps the address readable
    (/desk/gohighlevel/setupguide), and read-only permissions remove the Save
    button: the page is documentation, not a record anybody edits.
    """
    try:
        from .docs import SCOPE_HTML, SETUP_TEMPLATE

        fields = [
            {"fieldname": "tab_setup", "fieldtype": "Tab Break", "label": "Setup guide"},
            {
                "fieldname": "setup_html",
                "fieldtype": "HTML",
                "label": "Setup guide",
                "options": SETUP_TEMPLATE.replace("%%SITE%%", frappe.local.site),
            },
            {"fieldname": "tab_scope", "fieldtype": "Tab Break", "label": "What syncs"},
            {"fieldname": "scope_html", "fieldtype": "HTML", "label": "What syncs", "options": SCOPE_HTML},
        ]
        readonly = [{"role": "System Manager", "read": 1, "write": 0, "create": 0,
                     "delete": 0, "export": 1, "print": 1, "email": 0, "share": 1, "report": 1}]
        if frappe.db.exists("DocType", GUIDE_DOCTYPE):
            doc = frappe.get_doc("DocType", GUIDE_DOCTYPE)
            changed = False
            for spec in fields:
                row = next((f for f in doc.fields if f.fieldname == spec["fieldname"]), None)
                if row is None:
                    doc.append("fields", spec)
                    changed = True
                elif row.options != spec["options"]:
                    row.options = spec["options"]
                    changed = True
            if changed:
                doc.flags.ignore_permissions = True
                doc.flags.ignore_links = True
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
                    "permissions": readonly,
                }
            ).insert(ignore_permissions=True)

        # one page only: drop the two earlier attempts
        for legacy in ("SetupGuide", "GoHighLevel Guide"):
            if legacy != GUIDE_DOCTYPE and frappe.db.exists("DocType", legacy):
                frappe.delete_doc("DocType", legacy, force=True, ignore_permissions=True)
        stale = frappe.db.get_value("Web Page", {"route": ["in", ["gohighlevel-guide", "setup-guide"]]})
        if stale:
            frappe.delete_doc("Web Page", stale, force=True, ignore_permissions=True)
        frappe.db.commit()
    except Exception:
        frappe.log_error(title="gohighlevel_app: guide page", message=frappe.get_traceback())



WORKSPACE_LINKS = [
    {"label": "Locations", "type": "Link", "link_type": "DocType", "link_to": "GoHighLevel Set", "icon": "map-pin"},
    {"label": "Sync Log", "type": "Link", "link_type": "DocType", "link_to": "GoHighLevel Sync Log", "icon": "list"},
    {"label": "Setup Guide", "type": "Link", "link_type": "DocType", "link_to": GUIDE_DOCTYPE, "icon": "book-open"},
]


def ensure_workspace() -> None:
    """The module sidebar: three English entries pointing at real doctypes."""
    try:
        name = frappe.db.get_value("Workspace", {"module": MODULE})
        if not name:
            return
        ws = frappe.get_doc("Workspace", name)
        ws.set("links", [])
        ws.append("links", {"label": "GoHighLevel", "type": "Card Break"})
        for row in WORKSPACE_LINKS:
            ws.append("links", row)
        ws.flags.ignore_links = True
        ws.flags.ignore_mandatory = True
        ws.save(ignore_permissions=True)
        frappe.db.commit()
        frappe.clear_cache()
    except Exception:
        frappe.log_error(title="gohighlevel_app: workspace", message=frappe.get_traceback())


SIDEBAR_ITEMS = [
    {"label": "Home", "type": "Link", "link_type": "Workspace", "link_to": "gohighlevel", "icon": "home"},
    {"label": "Locations", "type": "Link", "link_type": "DocType", "link_to": "GoHighLevel Set", "icon": "map-pin"},
    {"label": "Sync Log", "type": "Link", "link_type": "DocType", "link_to": "GoHighLevel Sync Log", "icon": "list"},
    {"label": "Setup Guide", "type": "Link", "link_type": "DocType", "link_to": GUIDE_DOCTYPE, "icon": "book-open"},
]


def ensure_sidebar() -> None:
    """The left rail comes from the site's Custom Sidebar, not the workspace.

    Frappe v16 keeps a Custom Sidebar per module that overrides the workspace
    links; editing the workspace alone leaves the rail unchanged.
    """
    try:
        names = frappe.get_all("Custom Sidebar", filters={"module": MODULE}, pluck="name")
        doc = frappe.get_doc("Custom Sidebar", names[0]) if names else frappe.new_doc("Custom Sidebar")
        doc.module = MODULE
        doc.label = "GoHighLevel"
        doc.header_icon = "share-2"
        doc.set("sidebar_items", [])
        for row in SIDEBAR_ITEMS:
            doc.append("sidebar_items", row)
        doc.flags.ignore_permissions = True
        doc.save(ignore_permissions=True)
        frappe.db.commit()
        frappe.clear_cache()
    except Exception:
        frappe.log_error(title="gohighlevel_app: custom sidebar", message=frappe.get_traceback())


def ensure_assets_link() -> None:
    """Symlink this app's public/ into sites/assets so its logo is served.

    Frappe links an app's assets at install time; an app that grows a public/
    directory later never gets the link, and the desk app tile falls back to a
    broken image.
    """
    try:
        import os

        sites = frappe.local.sites_path
        target = os.path.join(sites, "assets", APP_NAME)
        source = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "public"))
        if not os.path.isdir(source):
            return
        if os.path.islink(target):
            if os.path.realpath(target) == os.path.realpath(source):
                return
            os.unlink(target)
        if not os.path.exists(target):
            os.symlink(os.path.relpath(source, os.path.dirname(target)), target)
    except Exception:
        frappe.log_error(title="gohighlevel_app: assets link", message=frappe.get_traceback())


def align_module_name() -> None:
    """Make the module name everywhere match ``modules.txt``.

    A site that ran the previous version keeps a Module Def spelled
    ``Gohighlevel``; this app ships ``gohighlevel``. The desk matches module
    names exactly, so a mismatch drops the app's pages into whichever sidebar
    it fell back to (usually Accounts).
    """
    try:
        rows = frappe.get_all("Module Def", filters={"app_name": APP_NAME}, fields=["name"])
        names = [row["name"] for row in rows]
        if MODULE not in names:
            if names:
                frappe.db.sql(
                    "update `tabModule Def` set name=%s, module_name=%s where name=%s",
                    (MODULE, MODULE, names[0]),
                )
            else:
                frappe.get_doc(
                    {"doctype": "Module Def", "module_name": MODULE, "app_name": APP_NAME}
                ).insert(ignore_permissions=True)

        for doctype in frappe.get_all(
            "DocType", filters={"name": ["in", ["GoHighLevel Set", "GoHighLevel Sync Log", GUIDE_DOCTYPE]]},
            pluck="name",
        ):
            frappe.db.set_value("DocType", doctype, "module", MODULE)
        for workspace in frappe.get_all("Workspace", filters={"name": "gohighlevel"}, pluck="name"):
            frappe.db.set_value("Workspace", workspace, "module", MODULE)
        if frappe.db.exists("DocType", "Custom Sidebar"):
            for row in frappe.get_all("Custom Sidebar", filters={"module": ["like", "%ighlevel%"]}, pluck="name"):
                frappe.db.set_value("Custom Sidebar", row, "module", MODULE)
        frappe.db.commit()
        frappe.clear_cache()
    except Exception:
        frappe.log_error(title="gohighlevel_app: align module name", message=frappe.get_traceback())


def ensure_webhook_url() -> None:
    """Fill in the copy-ready webhook address for every existing location."""
    try:
        for row in frappe.get_all("GoHighLevel Set", fields=["name", "webhook_key"]):
            if not row.webhook_key:
                continue
            url = (
                f"https://{frappe.local.site}/api/method/"
                f"gohighlevel_app.api.webhook?key={row.webhook_key}"
            )
            if frappe.db.get_value("GoHighLevel Set", row.name, "webhook_url") != url:
                frappe.db.set_value("GoHighLevel Set", row.name, "webhook_url", url)
    except Exception:
        frappe.log_error(title="gohighlevel_app: webhook url", message=frappe.get_traceback())


def after_migrate() -> None:
    """Self-heal the database-level setup after any ``bench migrate``.

    The pieces here are not code: custom fields, the guide page, the sidebar and
    the assets link. A site that only runs ``bench update`` must end up in the
    same state as a fresh install, otherwise every site needs hand work.
    """
    align_module_name()
    repair_legacy_fields()
    ensure_custom_fields()
    ensure_guide_page()
    ensure_workspace()
    ensure_sidebar()
    ensure_assets_link()
    frappe.db.commit()

