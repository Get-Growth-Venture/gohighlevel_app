import frappe
from frappe import _
from frappe.model.document import Document


class GoHighLevelSet(Document):
    def before_insert(self):
        if not self.webhook_key:
            self.webhook_key = frappe.generate_hash(length=32)

    def before_save(self):
        self.webhook_url = self.build_webhook_url()

    def build_webhook_url(self) -> str:
        """The exact address to paste into GoHighLevel, key included."""
        return (
            f"https://{frappe.local.site}/api/method/"
            f"gohighlevel_app.api.webhook?key={self.webhook_key or ''}"
        )

    def on_trash(self):
        """Deleting a location must never take contacts with it.

        Frappe offers "delete linked documents" in its delete dialog, and that
        option removes every Contact pointing here. Refuse the plain delete and
        point at the action that detaches first.
        """
        if frappe.flags.get("ghl_detach_on_delete"):
            return
        linked = frappe.db.count("Contact", {"custom_custom_gohighlevel_locationid": self.name})
        if linked:
            frappe.throw(
                _(
                    "{0} contacts still point at this location. Deleting it would take them "
                    "with it. Use <b>Detach and delete</b> on the location record instead: it "
                    "clears the link first, then deletes this record, and leaves the contacts alone."
                ).format(linked),
                title=_("Contacts are linked to this location"),
            )
