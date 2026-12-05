"""Removing the app must not leave the site in a broken state.

Uninstalling deletes the connector's DocTypes. Left behind, the custom fields
would point at a DocType that no longer exists, and every Contact form would
fail to load.
"""

from __future__ import annotations

import frappe

CONTACT_FIELDS = (
    "custom_gohighlevel_contact_id",
    "custom_custom_gohighlevel_locationid",
    "custom_ghl_sync_hash",
    "custom_ghl_sync_origin",
    "custom_ghl_deleted",
    "custom_ghl_deleted_on",
    "custom_ghl_tags",
    "custom_ghl_source",
)
ADDRESS_FIELDS = ("custom_ghl_contact_id", "locationid", "custom_box")
GUIDE_DOCTYPE = "GoHighLevel Guide"


def before_uninstall() -> None:
    """Drop the fields and pages this app added, and stop the scheduler work."""
    if frappe.db.exists("DocType", "GoHighLevel Set"):
        running = frappe.get_all("GoHighLevel Set", filters={"enabled": 1}, pluck="name")
        if running:
            frappe.throw(
                "These locations are still syncing: {0}. Turn them off first — "
                "uninstalling while a pull or a queue job is writing would leave "
                "half-written contacts behind.".format(", ".join(running)),
                title="Stop syncing before uninstalling",
            )
        for row in frappe.get_all("GoHighLevel Set", pluck="name"):
            frappe.cache().delete_value(f"gohighlevel_pull:{row}")

    for doctype, fields in (("Contact", CONTACT_FIELDS), ("Address", ADDRESS_FIELDS)):
        if not frappe.db.exists("DocType", doctype):
            continue
        # Clear the values first: dropping a column that a queue job still writes
        # to leaves half-deleted rows behind.
        try:
            frappe.db.sql(
                f"update `tab{doctype}` set "
                + ", ".join(f"`{field}` = NULL" for field in fields)
                + " where 1=1"
            )
            frappe.db.commit()
        except Exception:
            frappe.log_error(title="gohighlevel_app: uninstall clear values",
                             message=frappe.get_traceback())

        for field in fields:
            name = f"{doctype}-{field}"
            if frappe.db.exists("Custom Field", name):
                frappe.delete_doc("Custom Field", name, force=True, ignore_permissions=True)

    if frappe.db.exists("DocType", GUIDE_DOCTYPE):
        frappe.delete_doc("DocType", GUIDE_DOCTYPE, force=True, ignore_permissions=True)

    workspace = frappe.db.get_value("Workspace", {"module": "Gohighlevel"})
    if workspace:
        ws = frappe.get_doc("Workspace", workspace)
        rows = [row for row in ws.shortcuts if row.link_to == GUIDE_DOCTYPE]
        if rows:
            ws.shortcuts = [row for row in ws.shortcuts if row.link_to != GUIDE_DOCTYPE]
            ws.flags.ignore_mandatory = True
            ws.save(ignore_permissions=True)

    frappe.db.commit()
    frappe.clear_cache()
