frappe.ui.form.on("GoHighLevel Set", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		if (frm.doc.webhook_key) {
			frm.add_custom_button(__("Reset webhook key"), () => reset_key(frm));
		}

		if (frm.doc.enabled) {
			frm.add_custom_button(__("Sync contacts now"), () => sync_now(frm));
		}

		frm.add_custom_button(__("Delete (keep synced contacts)"), () => detach_and_delete(frm));
		frm.add_custom_button(__("Delete with synced data"), () => purge_location(frm));
	},
});

function sync_now(frm) {
	frappe.confirm(__("Pull every contact of this location from GoHighLevel now?"), () => {
		frappe.call({
			method: "gohighlevel_app.api.sync_location",
			args: { location_id: frm.doc.location_id },
			freeze: true,
			freeze_message: __("Queueing..."),
			callback: () => {
				frappe.show_alert({
					message: __("Sync queued. Watch GoHighLevel Sync Log."),
					indicator: "green",
				});
			},
		});
	});
}

function reset_key(frm) {
	frappe.confirm(
		__("Every URL you handed out stops working. Continue?"),
		() => {
			frappe.call({
				method: "gohighlevel_app.api.reset_webhook_key",
				args: { location_id: frm.doc.name },
				freeze: true,
				callback: () => {
					frappe.show_alert({ message: __("Key rotated."), indicator: "orange" });
					frm.reload_doc();
				},
			});
		}
	);
}

function detach_and_delete(frm) {
	frappe.confirm(
		__(
			"This clears the GoHighLevel location from every contact, then deletes this record. Contacts stay. The link to GoHighLevel is gone for good."
		),
		() => {
			frappe.call({
				method: "gohighlevel_app.api.detach_and_delete",
				args: { location_id: frm.doc.name },
				freeze: true,
				callback: (r) => {
					const n = (r.message || {}).detached_contacts || 0;
					frappe.show_alert({
						message: __("{0} contacts detached, location deleted.", [n]),
						indicator: "orange",
					});
					frappe.set_route("List", "GoHighLevel Set");
				},
			});
		}
	);
}

function purge_location(frm) {
	frappe.confirm(
		__(
			"This deletes the location AND every contact the sync created for it, returning the site to the state before the connection. Contacts created in this ERP are untouched. It cannot be undone."
		),
		() => {
			frappe.confirm(
				__("Last check: {0}. Delete them?", [
					__("all contacts that came from this GoHighLevel location"),
				]),
				() => {
					frappe.call({
						method: "gohighlevel_app.api.purge_location",
						args: { location_id: frm.doc.name },
						freeze: true,
						callback: () => {
							frappe.show_alert({
								message: __("Deletion queued. Watch GoHighLevel Sync Log."),
								indicator: "orange",
							});
							frappe.set_route("List", "GoHighLevel Set");
						},
					});
				}
			);
		}
	);
}
