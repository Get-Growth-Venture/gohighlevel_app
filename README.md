# GoHighLevel ↔ Frappe connector

Two-way contact synchronisation between **GoHighLevel** (marketing / sales) and
**Frappe / ERPNext** (accounting, projects, operations).

- **GoHighLevel is where people work.** Leads, tags, owners and conversations live there.
- **Frappe is the system of record.** Customers, quotes, invoices and projects live there.
- The connector keeps the *person* in sync between the two without either side
  overwriting the other's business data.

## What is synchronised

| Data | Direction | Notes |
|---|---|---|
| First / last / full name | both | conflict policy applies |
| Email, phone | both | normalised before comparing |
| Address (line, city, state, postal code, country) | both | one Address per contact |
| Tags, source, owner, DND | **GoHighLevel → Frappe only** | marketing data never edited from Frappe |
| Customer link, contact status | **Frappe only** | never sent to GoHighLevel |
| Deletions | both | soft delete, see below |

## Requirements

- Frappe v16 (tested on v16.56). The v15 code paths are source-verified but
  not exercised, so the version range is deliberately narrow.
- Python 3.10+
- A GoHighLevel **Private Integration Token** for each sub-account

No extra Python packages are required — the connector talks to the REST API
directly and only depends on `requests`, which ships with Frappe.

## Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/Get-Growth-Venture/gohighlevel_app
bench --site erp.example.com install-app gohighlevel_app
```

The app creates its own custom fields on `Contact` and `Address` during
install. It does **not** ship fixtures, so it can never overwrite unrelated
custom fields on your site.

## Configuration

1. Open **GoHighLevel Set** → **New**.
2. Enter the **Location ID** (the sub-account id) and its **Private Integration Token**.
3. Save, then use the **Show webhook URL** button — it copies a URL that already
   contains the generated `?key=` value.
4. In GoHighLevel, create a workflow (or a marketplace app) that POSTs to that URL
   for the events `ContactCreate`, `ContactUpdate` and `ContactDelete`.
5. Tick **Enabled** and press **Sync contacts now** to pull the existing contacts.

### Sync direction

Each location has a **Sync Direction** switch, so the behaviour can be changed
without touching code:

| Direction | Inbound (GHL → Frappe) | Outbound (Frappe → GHL) |
|---|---|---|
| `Two-way` (default) | yes | yes |
| `GHL to Frappe` | yes | **no** — Frappe is a read-only mirror |
| `Frappe to GHL` | **no** | yes |

This mirrors how the commercial Odoo connector exposes direction as a setting
rather than hard-coding it.

### Conflict policy

| Policy | Behaviour |
|---|---|
| `Latest wins` (default) | the side with the newer timestamp wins; on a tie GoHighLevel wins |
| `GHL wins` | GoHighLevel always overwrites the local value |
| `Frappe wins` | local edits are never overwritten from GoHighLevel |

Whichever policy is active, every overwritten or rejected value is written to
**GoHighLevel Sync Log**, so nothing is silently lost.

### Deletions

GoHighLevel itself only soft-deletes contacts (they can be restored for 60
days), so the connector mirrors that behaviour instead of removing rows:

- deleted in GoHighLevel → `Deleted in GoHighLevel` is ticked on the Contact,
  the row is kept for invoices and projects that reference it;
- deleted in Frappe → the contact is deleted in GoHighLevel too.

## Upgrading a site that ran the old app

The abandoned version of this app left three orphan tables (`tabGoHighLevel_Set`,
`tabGoHighLevel_contacts`, `tabGoHighLevel_data`) and a `Contact` link field
pointing at a DocType called `GoHighLevel_Set` (underscore), which no longer
exists. Installing this app:

- creates the new `GoHighLevel Set` DocType (space),
- repoints the existing `custom_custom_gohighlevel_locationid` field at it, so
  the Contact form resolves and saves again,
- leaves the orphan tables untouched. Drop them manually once the old data has
  been reviewed — they are not read by this app.

Existing `custom_gohighlevel_contact_id` values are reused as-is, so contacts
already synced by the old app keep their identity.

## How the sync avoids an infinite loop

The previous version of this app pushed on every save and pulled on every
webhook, which produced an endless ping-pong and eventually broke saving
contacts altogether. Five independent guards prevent that:

1. **Origin flag** — every write that comes from GoHighLevel is saved with
   `doc.flags.ignore_ghl_sync = True`; the outbound hook returns immediately.
2. **Echo suppression** — after a successful push the connector stores a hash of
   the shared fields. When GoHighLevel echoes the same values back, the inbound
   handler recognises the hash and does nothing.
3. **Bypass writes** — sync bookkeeping (`custom_ghl_sync_hash`,
   `custom_gohighlevel_contact_id`) is written with `frappe.db.set_value`, which
   does not fire document events.
4. **Queue de-duplication** — pushes are enqueued with
   `job_id = ghl:<contact>`, so a bulk import of 500 rows cannot spawn 500
   concurrent jobs for the same record.
5. **Field ownership** — marketing fields and accounting fields are never sent
   in both directions, so they cannot fight each other.

Nothing in the outbound path ever raises: a failed push is logged and retried;
it can never block a user from saving a contact.

## Manual actions

- **Contact form → Sync to GoHighLevel** — push one contact immediately.
- **GoHighLevel Set → Sync contacts now** — queue a full pull for one location.
- **GoHighLevel Sync Log → Retry** (on a failed row) — replay one event.

## Troubleshooting

Start with **GoHighLevel Sync Log**. Each row records direction, status
(`Success`, `Skipped`, `Conflict`, `Failed`), the event name, the contact and a
readable message. Filter by `Failed` after a bulk import.

Common cases:

| Symptom | Cause |
|---|---|
| `Rejected: unknown location` | the Location ID in the URL does not exist in GoHighLevel Set |
| `Rejected: invalid webhook key` | the `?key=` in the webhook URL does not match the one on the record |
| `no private integration token` | the location exists but the token is empty |
| Contacts pushed but not pulled | the webhook is not configured for `ContactUpdate` |

## Tests

The mapping and conflict logic is pure Python and needs no site:

```bash
python3 -m unittest discover -s tests -v
```

## Licence

MIT
