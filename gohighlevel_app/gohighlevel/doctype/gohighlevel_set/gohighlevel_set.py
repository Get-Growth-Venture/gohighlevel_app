import frappe
from frappe.model.document import Document


class GoHighLevelSet(Document):
    def before_insert(self):
        if not self.webhook_key:
            self.webhook_key = frappe.generate_hash(length=32)
