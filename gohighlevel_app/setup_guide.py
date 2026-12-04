"""The in-app setup guide shown at /ghl-setup."""

SETUP_PAGE_HTML = """<h2>GoHighLevel real-time sync &mdash; setup guide</h2>
<p>This site keeps its contacts in step with one GoHighLevel sub-account.
Two things make that work, and both are already done for you:</p>
<ul>
  <li>The connector app is installed on this site.</li>
  <li>A GoHighLevel Private Integration token is stored under <b>GoHighLevel Set</b>.</li>
</ul>
<p>What is left is telling GoHighLevel to <i>call this site</i> whenever a contact changes.
That is a one-time job of about ten minutes, done entirely inside GoHighLevel.</p>

<h3>Step 1 &mdash; get your webhook URL</h3>
<p>Open <b>GoHighLevel Set</b> in ERPNext and copy the <b>Webhook Key</b> shown there.
Your webhook URL is:</p>
<pre>https://THIS-SITE/api/method/gohighlevel_app.api.webhook?key=YOUR-WEBHOOK-KEY</pre>
<p>Replace <code>THIS-SITE</code> with the address of this ERPNext site and
<code>YOUR-WEBHOOK-KEY</code> with the key you copied. Treat it like a password:
anyone holding it can post contact events into this site.</p>

<h3>Step 2 &mdash; create the workflow</h3>
<p>In GoHighLevel open <b>Automation &rarr; Workflows &rarr; Create workflow</b>.
Name it <b>Frappe contact sync</b>. Create it inside the sub-account that matches
this site &mdash; a workflow belonging to another location will never reach this site.</p>

<h3>Step 3 &mdash; add three triggers</h3>
<p>Add one trigger for each event:</p>
<ul>
  <li><b>Contact Created</b></li>
  <li><b>Contact Updated</b></li>
  <li><b>Contact Deleted</b></li>
</ul>
<p>All three can live in the same workflow, one after another.</p>

<h3>Step 4 &mdash; add a Custom Webhook action after each trigger</h3>
<p>For every trigger add the action <b>Custom Webhook</b> with:</p>
<ul>
  <li>Method: <b>POST</b></li>
  <li>URL: the address from step 1</li>
  <li>Body: the JSON below that matches the trigger</li>
</ul>

<p><b>After Contact Created</b></p>
<pre>{
  "type": "ContactCreate",
  "id": "{{contact.id}}"
}</pre>

<p><b>After Contact Updated</b></p>
<pre>{
  "type": "ContactUpdate",
  "id": "{{contact.id}}"
}</pre>

<p><b>After Contact Deleted</b></p>
<pre>{
  "type": "ContactDelete",
  "id": "{{contact.id}}"
}</pre>

<p>The key in the URL already identifies this location, so the body only has to
carry the event type and the contact id.</p>

<h3>Step 5 &mdash; publish</h3>
<p>Set the workflow to <b>Published</b>. A draft workflow sends nothing, and this is
the step people most often miss.</p>

<h3>Step 6 &mdash; test it</h3>
<ol>
  <li>In GoHighLevel open any contact and change a phone number.</li>
  <li>Wait about ten seconds.</li>
  <li>Open the same contact here. The new number means the link works.</li>
</ol>
<p>Only problems are written to <b>GoHighLevel Sync Log</b> &mdash; a <b>Failed</b> row
records the exact reason, most often a wrong key or a workflow that was never published.
An empty log with a phone number that did not change means the request never reached
this site at all.</p>

<h3>What you should expect afterwards</h3>
<ul>
  <li>A contact added, edited or deleted in GoHighLevel changes here within seconds.</li>
  <li>Editing a contact here also updates GoHighLevel, unless the sync direction
      is set to <b>GHL to Frappe</b>.</li>
  <li>Changing a contact here never creates a loop: the connector recognises its own
      writes and ignores them.</li>
</ul>

<h3>If nothing arrives</h3>
<ul>
  <li>Check the workflow is <b>published</b> and belongs to the right sub-account.</li>
  <li>Check the key in the URL matches <b>Webhook Key</b> on GoHighLevel Set.</li>
  <li>Check <b>Enabled</b> is ticked and the location id is filled in.</li>
  <li>Open <b>GoHighLevel Sync Log</b> &mdash; a rejected call is recorded there with
      its reason. If the log is empty, the request never reached this site.</li>
</ul>
"""
