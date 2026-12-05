frappe.ui.form.on("GoHighLevel Set", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		if (frm.doc.webhook_key) {
			frm.add_custom_button(__("Real-time sync setup"), () => show_webhook_guide(frm));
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

function show_webhook_guide(frm) {
	const url = `${window.location.origin}/api/method/gohighlevel_app.api.webhook?key=${frm.doc.webhook_key}`;

	const code = (text, id) => `
		<div style="position:relative;margin:2px 0 10px">
			<pre id="${id}" style="background:#f4f5f6;padding:8px;border-radius:6px;margin:0;
				font-size:12px;white-space:pre-wrap;word-break:break-all">${frappe.utils.escape_html(text)}</pre>
			<button class="btn btn-xs btn-default" style="position:absolute;top:4px;right:4px"
				onclick="frappe.utils.copy_to_clipboard(document.getElementById('${id}').innerText)">Copy</button>
		</div>`;

	const step = (n, text) => `
		<div style="margin:14px 0 6px;font-weight:600">${n}. ${text}</div>`;

	const body = (type) => `{"type": "${type}", "id": "{{contact.id}}"}`;

	frappe.msgprint({
		title: __("Connect GoHighLevel to this site"),
		wide: true,
		message: `
			<div style="font-size:13px">
				${step(1, __("Copy this URL"))}
				${code(url, "ghl-url")}

				${step(2, __("GoHighLevel → Automation → Workflows → Create workflow"))}
				<p style="margin:0">${__("Name it <b>Frappe sync</b>, inside this sub-account.")}</p>

				${step(3, __("Add three triggers"))}
				<p style="margin:0">Contact Created · Contact Updated · Contact Deleted</p>

				${step(4, __("After each trigger add the action <b>Custom Webhook</b>"))}
				<p style="margin:0 0 6px">Method <b>POST</b>, URL from step 1, body:</p>
				<p style="margin:0;font-size:12px">Contact Created →</p>${code(body("ContactCreate"), "b1")}
				<p style="margin:0;font-size:12px">Contact Updated →</p>${code(body("ContactUpdate"), "b2")}
				<p style="margin:0;font-size:12px">Contact Deleted →</p>${code(body("ContactDelete"), "b3")}

				${step(5, __("Publish the workflow"))}
				<p style="margin:0">${__("A draft workflow sends nothing.")}</p>

				${step(6, __("Test"))}
				<p style="margin:0">${__("Change a phone number in GoHighLevel, wait ten seconds, look at the contact here.")}</p>

				<div style="margin-top:18px;padding-top:12px;border-top:1px solid #e5e7eb;font-size:12px">
					<div style="font-weight:600;margin-bottom:6px">${__("What this link syncs")}</div>
					<div>${__("Both directions: name, email, phone, address.")}</div>
					<div>${__("GoHighLevel only: tags, source, owner.")}</div>
					<div>${__("This ERP only: customer link, contact status.")}</div>
					<div>${__("Never: pipelines, opportunities, quotes, invoices, projects, attachments.")}</div>
					<div style="margin-top:6px">${__("Deleted in GoHighLevel = archived here. Deleted here = also deleted in GoHighLevel.")}</div>
				</div>
			</div>`,
	});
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
