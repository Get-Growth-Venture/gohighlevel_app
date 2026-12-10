"""The guide page: static HTML, filled in with this site's own address."""

from __future__ import annotations

import frappe
from frappe.model.document import Document

from gohighlevel_app.docs import SCOPE_HTML, SETUP_TEMPLATE


class GoHighLevelGuide(Document):
    def onload(self):
        """Bake this site's address into the guide before it is rendered.

        The webhook address contains the site name, so it cannot live in the
        doctype definition; it is substituted here instead.
        """
        for fieldname, html in (
            ("setup_html", SETUP_TEMPLATE.replace("%%SITE%%", frappe.local.site)),
            ("scope_html", SCOPE_HTML),
        ):
            field = self.meta.get_field(fieldname)
            if field:
                field.options = html
