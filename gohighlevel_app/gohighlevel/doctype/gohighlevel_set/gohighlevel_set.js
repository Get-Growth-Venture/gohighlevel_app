frappe.ui.form.on("GoHighLevel Set", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		if (frm.doc.webhook_key) {
			frm.add_custom_button(__("Show webhook URL"), () => {
				const url = `${window.location.origin}/api/method/gohighlevel_app.api.webhook?key=${frm.doc.webhook_key}`;
				frappe.msgprint({
					title: __("Webhook URL"),
					message: `<code style="word-break:break-all">${url}</code>`,
					indicator: "blue",
				});
			});
		}

		if (frm.doc.enabled) {
			frm.add_custom_button(__("Sync contacts now"), () => {
				frappe.confirm(
					__("Pull every contact of this location from GoHighLevel now?"),
					() => {
						frappe.call({
							method: "gohighlevel_app.api.sync_location",
							args: { location_id: frm.doc.location_id },
							freeze: true,
							freeze_message: __("Queueing..."),
							callback: () => {
								frappe.show_alert({
									message: __("Sync queued. Progress is recorded in GoHighLevel Sync Log."),
									indicator: "green",
								});
							},
						});
					}
				);
			});
		}
	},
});
