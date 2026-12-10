"""Documentation pages: how to connect, and what the connection does.

SETUP_TEMPLATE contains %%SITE%%, replaced with the site name at install time —
the address has to be the real one, a reader cannot be expected to assemble it.
"""

SETUP_TEMPLATE = """<div style="max-width:860px;font-size:13px;line-height:1.7;color:#1f2937">

<div style="padding:14px 16px;background:#f8fafc;border:1px solid #e5e7eb;border-radius:8px;margin-bottom:22px">
  <div style="font-size:15px;font-weight:600;margin-bottom:4px">Connect GoHighLevel to this ERP</div>
  <div style="color:#6b7280">One-time setup, about ten minutes. You need administrator access to the GoHighLevel sub-account and to this ERP site.</div>
</div>

<div style="font-size:12.5px;color:#6b7280;margin-bottom:22px;padding:10px 14px;background:#f8fafc;border-left:3px solid #cbd5e1;border-radius:4px">
  Before you start: the connector is installed on this site, a <b>Private Integration Token</b> is saved on
  <b>GoHighLevel Set</b>, and that record is <b>Enabled</b>.
</div>

<div style="border:1px solid #e5e7eb;border-radius:8px;padding:16px 18px;margin-bottom:14px">
  <div style="font-weight:600;font-size:14px;margin-bottom:10px">Step 1 &nbsp;Get your webhook address</div>

  <p style="margin:0 0 10px">This is the address GoHighLevel will call whenever a contact changes.
  It is already written on the location record &mdash; you never have to assemble it by hand.</p>

  <p style="margin:0 0 8px">Open the location record and copy the whole <b>Webhook URL</b> field
  (it already carries the key). It looks like this:</p>

  <pre style="background:#f6f8fa;border:1px solid #e5e7eb;border-radius:6px;padding:12px 14px;margin:0 0 12px;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;white-space:pre-wrap;word-break:break-all">https://%%SITE%%/api/method/gohighlevel_app.api.webhook?key=<b style="color:#b91c1c">your-key</b></pre>

  <p style="margin:0 0 8px">Copy that field rather than typing the address: the key inside it changes
  whenever <b>Reset webhook key</b> is used, and the field follows along.</p>

  <p style="margin:0 0 8px;color:#92400e;background:#fffbeb;border-left:3px solid #f59e0b;padding:8px 10px;border-radius:4px">
    Keep the finished address somewhere handy &mdash; step 4 needs it twice.
    Treat it like a password: anyone holding it can post contact events into this site.
    If it leaks, use <b>Reset webhook key</b> and paste the new address into GoHighLevel again.
  </p>
</div>

<div style="border:1px solid #e5e7eb;border-radius:8px;padding:16px 18px;margin-bottom:14px">
  <div style="font-weight:600;font-size:14px;margin-bottom:10px">Step 2 &nbsp;Create an empty workflow</div>

  <ol style="margin:0 0 10px;padding-left:20px">
    <li>In GoHighLevel open <b>Automation &rarr; Workflows</b>.</li>
    <li>Click <b>+ Create Workflow</b> in the top right.</li>
    <li>In the menu that opens choose <b>Start from scratch</b> &mdash; the plain canvas.</li>
  </ol>

  <p style="margin:0 0 12px;color:#6b7280">
    Do not use the AI box on that page, and do not start from a template. Both build a structure this
    connector does not understand and you would have to start again.
  </p>

  <table style="border-collapse:collapse;width:100%;font-size:12.5px;margin-bottom:12px">
    <tr style="background:#f3f4f6">
      <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">If the menu reads differently</th>
      <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Choose</th>
    </tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Start from scratch / Blank workflow</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">this one</td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Templates</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">no</td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Product / subscription / company workflows</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">no</td></tr>
  </table>

  <p style="margin:0">Name it <i>Frappe sync</i>. The workflow must belong to the sub-account shown in the
  top bar of GoHighLevel &mdash; a workflow from another location never reaches this site.</p>
</div>

<div style="border:1px solid #e5e7eb;border-radius:8px;padding:16px 18px;margin-bottom:14px">
  <div style="font-weight:600;font-size:14px;margin-bottom:10px">Step 3 &nbsp;Add two triggers</div>

  <p style="margin:0 0 10px">A trigger is the "when". You need two: one for a new contact, one for a changed contact.</p>

  <div style="background:#f8fafc;border:1px solid #e5e7eb;border-radius:6px;padding:12px 14px;margin:0 0 12px">
    <div style="font-weight:600;margin-bottom:6px">Trigger 1 &mdash; new contacts</div>
    <ol style="margin:0;padding-left:20px">
      <li>Click <b>+ Add</b> in the top right of the canvas.</li>
      <li>In the panel, type <b>Contact</b> in the search box.</li>
      <li>Choose <b>Contact Created</b>.</li>
      <li>A form opens: give it any name, leave the filters empty, click <b>Save Trigger</b>.</li>
    </ol>
  </div>

  <div style="background:#f8fafc;border:1px solid #e5e7eb;border-radius:6px;padding:12px 14px;margin:0 0 12px">
    <div style="font-weight:600;margin-bottom:6px">Trigger 2 &mdash; changed contacts</div>
    <ol style="margin:0;padding-left:20px">
      <li>Click <b>+ Add</b> again.</li>
      <li>Type <b>Contact</b> again.</li>
      <li>Choose <b>Contact Changed</b>.</li>
      <li>Leave the filters empty &mdash; an unfiltered trigger fires on any edit, including a phone number.
          Click <b>Save Trigger</b>.</li>
    </ol>
  </div>

  <p style="margin:0 0 8px;color:#6b7280">You now have two trigger blocks. The second one is connected with a
  <b>dashed</b> line: that is a Go-To connection, which is how each trigger reaches its own action.
  Dashed is normal here, not a broken link.</p>

  <p style="margin:0;color:#6b7280">There is no trigger for a deleted contact in this sub-account.
  Deletions are found by the connector's daily comparison instead, with a delay of up to one day.</p>
</div>

<div style="border:1px solid #e5e7eb;border-radius:8px;padding:16px 18px;margin-bottom:14px">
  <div style="font-weight:600;font-size:14px;margin-bottom:10px">Step 4 &nbsp;Add a Custom Webhook action under each trigger</div>

  <ol style="margin:0 0 12px;padding-left:20px">
    <li>Click the small <b>+</b> directly under a trigger block.</li>
    <li>A panel opens listing everything an automation can do. Type <b>webhook</b> in its search box.</li>
    <li>Choose <b>Custom Webhook</b>.</li>
  </ol>

  <p style="margin:0 0 8px">A form appears on the right. Fill it exactly like this:</p>

  <p style="margin:0 0 10px;color:#6b7280;font-size:12.5px">
    GoHighLevel labels this action <b>premium</b>: every execution is metered and may be charged by
    GoHighLevel beyond the plan's allowance. Two executions per contact change is the expected cost.
  </p>

  <table style="border-collapse:collapse;width:100%;font-size:12.5px;margin-bottom:12px">
    <tr style="background:#f3f4f6">
      <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Field in GoHighLevel</th>
      <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">What to do</th>
    </tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Action name</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">Leave it, or rename to <i>Frappe sync</i></td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Event</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">Leave <b>CUSTOM</b></td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Method</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb"><b>POST</b></td></tr>
    <tr style="background:#fffbeb"><td style="padding:7px 10px;border:1px solid #e5e7eb"><b>URL</b></td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">Paste the whole address from step 1 &mdash; key included, no spaces, no line breaks</td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Authorization</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb"><b>None</b></td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Headers</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">Leave empty (ignore <i>Add item</i>)</td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Query parameters</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">Leave empty &mdash; the key is already in the URL</td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Content-Type</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb"><b>application/json</b></td></tr>
    <tr style="background:#fffbeb"><td style="padding:7px 10px;border:1px solid #e5e7eb"><b>Raw body</b></td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb"><b>Select everything in the box and delete it</b>, then paste one of the two bodies below</td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Save the response from this webhook</td>
        <td style="padding:7px 10px;border:1px solid #e5e7eb">Leave unticked</td></tr>
  </table>

  <p style="margin:0 0 6px"><b>The body you paste depends on the trigger it hangs under:</b></p>

  <div style="font-size:12px;color:#374151;margin-bottom:4px">Under <b>Contact Created</b></div>
  <pre style="background:#f6f8fa;border:1px solid #e5e7eb;border-radius:6px;padding:9px 12px;margin:0 0 10px;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px">{"type": "ContactCreate", "id": "{{contact.id}}"}</pre>

  <div style="font-size:12px;color:#374151;margin-bottom:4px">Under <b>Contact Changed</b></div>
  <pre style="background:#f6f8fa;border:1px solid #e5e7eb;border-radius:6px;padding:9px 12px;margin:0 0 10px;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px">{"type": "ContactUpdate", "id": "{{contact.id}}"}</pre>

  <p style="margin:0 0 10px">Click <b>Save action</b>. Then repeat this whole step under the other trigger.</p>

  <p style="margin:0;color:#92400e;background:#fffbeb;border-left:3px solid #f59e0b;padding:8px 10px;border-radius:4px">
    <b>Both actions must be switched on.</b> An action drawn grey, or one that reads
    <i>this action is disabled</i>, is skipped silently: GoHighLevel records it as <i>skipped</i> in the
    execution log and nothing ever reaches this site.
  </p>
</div>

<div style="border:1px solid #e5e7eb;border-radius:8px;padding:16px 18px;margin-bottom:14px">
  <div style="font-weight:600;font-size:14px;margin-bottom:10px">Step 5 &nbsp;Publish</div>
  <p style="margin:0">In the top right, switch the workflow from <b>Draft</b> to <b>Publish</b>.
  A draft workflow sends nothing &mdash; this is the step people most often miss.</p>
</div>

<div style="border:1px solid #e5e7eb;border-radius:8px;padding:16px 18px;margin-bottom:22px">
  <div style="font-weight:600;font-size:14px;margin-bottom:10px">Step 6 &nbsp;Verify</div>
  <ol style="margin:0 0 10px;padding-left:20px">
    <li>In GoHighLevel, open any contact and change the phone number.</li>
    <li>Wait about ten seconds.</li>
    <li>Open the same contact here. The new number means the link works.</li>
    <li>Open <b>GoHighLevel Sync Log</b>. Problems are recorded there with the reason.</li>
  </ol>
  <p style="margin:0;color:#065f46;background:#ecfdf5;border-left:3px solid #10b981;padding:8px 10px;border-radius:4px">
    A correct setup writes no log rows for successful changes &mdash; only failures and skips are recorded.
    Silence is success.
  </p>
</div>

<div style="font-weight:600;font-size:14px;margin:0 0 10px">If something does not work</div>
<table style="border-collapse:collapse;width:100%;font-size:12.5px;margin-bottom:20px">
  <tr style="background:#f3f4f6">
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Symptom</th>
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Most likely cause</th>
  </tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Nothing arrives, log stays empty</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">Workflow not published, built in the wrong sub-account, or a typo in the address</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Execution log says <b>skipped</b> / <i>action disabled</i></td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">That webhook action is switched off. Enable it and publish again</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">GoHighLevel shows 403</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">The key in the address no longer matches <b>Webhook Key</b> (was it reset?)</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Log shows <b>PAUSED</b></td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">The location is not enabled. Tick <b>Enabled</b> and GoHighLevel will retry</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Contact arrives, one field unchanged</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">That field belongs to the other system, or the conflict policy kept the local value</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Deleting a location is refused, or contacts vanish with it</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">Never use the plain Delete. Use <b>Detach and delete</b>: it clears the link on every contact first, then removes the location, and the contacts stay</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Changes here never reach GoHighLevel</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">Sync Direction is set to <b>GHL to Frappe</b> on the location record</td></tr>
</table>

</div>"""

SCOPE_HTML = """<div style="max-width:860px;font-size:13px;line-height:1.65;color:#1f2937">

<div style="padding:14px 16px;background:#f8fafc;border:1px solid #e5e7eb;border-radius:8px;margin-bottom:22px">
  <div style="font-size:15px;font-weight:600;margin-bottom:4px">What this connection does, and what it does not do</div>
  <div style="color:#6b7280">This link keeps <b>contact information</b> in step between GoHighLevel and this ERP.
  It does not make the two systems identical, and it is not a backup of either one.</div>
</div>

<div style="font-weight:600;font-size:14px;margin:0 0 8px">1 &nbsp;Synchronised, in both directions</div>
<table style="border-collapse:collapse;width:100%;font-size:12.5px;margin-bottom:22px">
  <tr style="background:#f3f4f6">
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Information</th>
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">GoHighLevel</th>
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">ERPNext</th>
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Note</th>
  </tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">First, last and full name</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">case differences are ignored</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Email (primary and additional)</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">stored lower case</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Phone</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">compared on digits only</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Address line 1, city, state, postal code</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">stored as a linked address, see section 7</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Company name</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">read / write</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">&nbsp;</td></tr>
</table>

<div style="font-weight:600;font-size:14px;margin:0 0 8px">2 &nbsp;Owned by one side only</div>
<table style="border-collapse:collapse;width:100%;font-size:12.5px;margin-bottom:22px">
  <tr style="background:#f3f4f6">
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">GoHighLevel only</th>
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">This ERP only</th>
  </tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb;vertical-align:top">
        Tags, contact source, assigned owner, marketing preferences and DND.
        Tags and source are copied here read-only for reporting.</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb;vertical-align:top">
        The customer link, contact status, and everything the ERP calculates from them
        (quotations, invoices, projects, balances).</td></tr>
</table>

<div style="font-weight:600;font-size:14px;margin:0 0 8px">3 &nbsp;Never synchronised</div>
<div style="border:1px solid #e5e7eb;border-radius:8px;padding:12px 16px;margin-bottom:22px;color:#374151">
  Sales pipelines and opportunities, campaigns and workflows, quotations, sales orders,
  invoices, payments, projects, tasks, timesheets, attachments, notes and activity history,
  and any field not listed in section 1 &mdash; including custom fields.
  <div style="color:#6b7280;margin-top:6px">This is a current scope, not a permanent limit:
  more can be added later, but only by changing this page first.</div>
</div>

<div style="font-weight:600;font-size:14px;margin:0 0 8px">4 &nbsp;Deleting</div>
<table style="border-collapse:collapse;width:100%;font-size:12.5px;margin-bottom:12px">
  <tr style="background:#f3f4f6">
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Where the deletion happens</th>
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">What happens on the other side</th>
  </tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">GoHighLevel</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">The contact here is archived and marked as deleted at the source. Nothing is destroyed.</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">This ERP</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">The contact is also deleted in GoHighLevel, unless the direction or the safety stop prevents it.</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">More than about 2% of contacts within ten minutes</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">Sending stops and a row appears in the log. This exists to survive a mistaken bulk delete.</td></tr>
</table>
<p style="margin:0 0 22px;color:#92400e;background:#fffbeb;border-left:3px solid #f59e0b;padding:8px 10px;border-radius:4px">
  GoHighLevel keeps deleted contacts for sixty days. Restoring one there does not restore the link
  automatically: check the contact here and link it again deliberately.
</p>

<div style="font-weight:600;font-size:14px;margin:0 0 8px">5 &nbsp;Identity and conflicts</div>
<div style="border:1px solid #e5e7eb;border-radius:8px;padding:12px 16px;margin-bottom:22px">
  <p style="margin:0 0 10px">Every synced contact keeps its <b>GoHighLevel contact id</b>. That id is what
  identifies the record; email and phone are only used to match a record the first time.</p>
  <table style="border-collapse:collapse;width:100%;font-size:12.5px">
    <tr style="background:#f3f4f6">
      <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Conflict policy</th>
      <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Behaviour</th>
    </tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">Latest wins (default)</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">The side that changed last keeps its value</td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">GoHighLevel wins</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">GoHighLevel is authoritative for shared fields</td></tr>
    <tr><td style="padding:7px 10px;border:1px solid #e5e7eb">This ERP wins</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">This ERP is authoritative for shared fields</td></tr>
  </table>
</div>

<div style="font-weight:600;font-size:14px;margin:0 0 8px">6 &nbsp;Timing and limits</div>
<ul style="margin:0 0 20px;padding-left:20px;color:#374151">
  <li>Changes typically arrive within one to three seconds.</li>
  <li>A full re-read of every contact can be started from the location record; it takes about ten minutes for six thousand contacts.</li>
  <li>Failures are retried, then recorded with the reason. Nothing is silently dropped.</li>
  <li>While the location is disabled, incoming events are refused so GoHighLevel keeps them for a retry.</li>
</ul>

<div style="font-weight:600;font-size:14px;margin:0 0 8px">7 &nbsp;When a form sends a different address</div>
<p style="margin:0 0 10px;color:#374151">The <b>Address Policy</b> on the location record decides. A supplier or customer
address is never touched in either case.</p>
<table style="border-collapse:collapse;width:100%;font-size:12.5px;margin-bottom:20px">
  <tr style="background:#f3f4f6">
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Policy</th>
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">What happens</th>
    <th style="text-align:left;padding:7px 10px;border:1px solid #e5e7eb">Use it when</th>
  </tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb"><b>Fill blanks only</b> (default)</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">The address on file is kept. Only fields that are empty are filled in.</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">The address record is business data that people maintain by hand</td></tr>
  <tr><td style="padding:7px 10px;border:1px solid #e5e7eb"><b>Keep history</b></td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">A different street becomes a new address record; the previous one is marked archived and stays searchable. Nothing is deleted.</td>
      <td style="padding:7px 10px;border:1px solid #e5e7eb">You want the trail of where a contact used to live or work</td></tr>
</table>

</div>"""


GUIDE_ROUTE = "gohighlevel-guide"
GUIDE_TITLE = "Setup guide"


GUIDE_ROUTE = "setup-guide"
GUIDE_TITLE = "Setup guide"


def guide_html(site: str) -> str:
    """The guide as one published page, with two anchors instead of tabs."""
    setup = SETUP_TEMPLATE.replace("%%SITE%%", site)
    nav = (
        '<div style="max-width:860px;padding:4px 4px 18px;font-size:13px;color:#6b7280">'
        '<a href="#setup" style="color:#2563eb;text-decoration:none;margin-right:18px">Setup steps</a>'
        '<a href="#scope" style="color:#2563eb;text-decoration:none">What syncs</a>'
        "</div>"
    )
    return (
        '<div style="max-width:900px;padding:0 4px">'
        + nav
        + '<div id="setup">' + setup + "</div>"
        + '<div id="scope" style="margin-top:36px">' + SCOPE_HTML + "</div>"
        + "</div>"
    )
