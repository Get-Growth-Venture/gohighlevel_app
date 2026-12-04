frappe.ui.form.on("GoHighLevel Set", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		if (frm.doc.webhook_key) {
			frm.add_custom_button(__("Real-time sync setup"), () => {
				show_webhook_guide(frm);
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
									message: __(
										"Sync queued. Progress is recorded in GoHighLevel Sync Log."
									),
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

function show_webhook_guide(frm) {
	const url = `${window.location.origin}/api/method/gohighlevel_app.api.webhook?key=${frm.doc.webhook_key}`;

	const body = (type) => `{\n  "type": "${type}",\n  "id": "{{contact.id}}"\n}`;

	const block = (text, id) => `
		<div style="position:relative;margin:4px 0 12px">
			<pre id="${id}" style="background:#f4f5f6;padding:10px;border-radius:6px;
				white-space:pre-wrap;word-break:break-all;margin:0;font-size:12px">${frappe.utils.escape_html(
					text
				)}</pre>
			<button class="btn btn-xs btn-default" style="position:absolute;top:6px;right:6px"
				onclick="frappe.utils.copy_to_clipboard(document.getElementById('${id}').innerText)">Copy</button>
		</div>`;

	const step = (n, title, inner) => `
		<div style="margin-bottom:16px">
			<div style="font-weight:600;margin-bottom:6px">${n}. ${title}</div>
			<div style="padding-left:14px;font-size:13px;color:#6c7680">${inner}</div>
		</div>`;

	frappe.msgprint({
		title: __("Real-time sync: connect GoHighLevel to this site"),
		wide: true,
		message: `
			<div style="font-size:13px">
				<p>GoHighLevel must be told to notify this site when a contact changes.
				This is a one-time setup per location, done inside GoHighLevel.</p>

				${step(1, "Copy this webhook URL", block(url, "ghl-url"))}

				${step(
					2,
					"In GoHighLevel: Automation → Workflows → Create workflow",
					`Name it <b>Frappe contact sync</b>. Create it inside this sub-account:
					<b>${frappe.utils.escape_html(frm.doc.location_name || frm.doc.location_id)}</b>.`
				)}

				${step(
					3,
					"Add a trigger for each event you want to sync",
					`<b>Contact Created</b>, <b>Contact Updated</b> and <b>Contact Deleted</b>.
					All three can live in the same workflow.`
				)}

				${step(
					4,
					"After each trigger add the action \u201cCustom Webhook\u201d",
					`Method: <b>POST</b><br>URL: the value copied in step 1<br>
					Body: the JSON below that matches the event.`
				)}

				<div style="margin:0 0 6px 14px;font-size:12px">
					Contact Created → <code>ContactCreate</code>
				</div>
				${block(body("ContactCreate"), "ghl-body-create")}

				<div style="margin:0 0 6px 14px;font-size:12px">
					Contact Updated → <code>ContactUpdate</code>
				</div>
				${block(body("ContactUpdate"), "ghl-body-update")}

				<div style="margin:0 0 6px 14px;font-size:12px">
					Contact Deleted → <code>ContactDelete</code>
				</div>
				${block(body("ContactDelete"), "ghl-body-delete")}

				${step(5, "Publish the workflow", `A workflow that is not published sends nothing.`)}

				${step(
					6,
					"Test it",
					`Change a phone number on any contact in GoHighLevel, wait ten seconds,
					then open <b>GoHighLevel Sync Log</b>. A <b>Success</b> row means it works;
					a <b>Failed</b> row shows the exact reason.`
				)}

				<p style="margin-top:14px;color:#6c7680">
					The key in the URL identifies this location, so the JSON body does not need
					to carry the location id.
				</p>
			</div>`,
	});
}
