frappe.ui.form.on("GoHighLevel Sync Log", {
	refresh(frm) {
		if (frm.doc.status === "Failed" && frm.doc.ghl_contact_id) {
			frm.add_custom_button(__("Retry"), () => {
				frappe.call({
					method: "gohighlevel_app.api.retry_failed_log",
					args: { log_name: frm.doc.name },
					freeze: true,
					callback: () => {
						frappe.show_alert({ message: __("Retried"), indicator: "green" });
						frm.reload_doc();
					},
				});
			});
		}
	},
});
