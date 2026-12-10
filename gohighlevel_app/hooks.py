app_name = "gohighlevel_app"
app_title = "GoHighLevel Integration"
app_publisher = "Get Growth Venture"
app_description = "Two-way contact sync between GoHighLevel and Frappe"
app_email = ""
app_license = "mit"

# ---------------------------------------------------------------------------
# Document events (outbound half of the sync)
# ---------------------------------------------------------------------------
# Every handler below is non-blocking: it only queues a background job. A failed
# push can never prevent a user from saving a contact.
doc_events = {
    "Contact": {
        "before_save": "gohighlevel_app.events.stamp_local_edit",
        "after_insert": "gohighlevel_app.events.after_insert",
        "on_update": "gohighlevel_app.events.on_update",
        "on_trash": "gohighlevel_app.events.on_trash",
    }
}

# ---------------------------------------------------------------------------
# Scheduled tasks (safety net for missed webhooks)
# ---------------------------------------------------------------------------
scheduler_events = {
    "daily_long": [
        "gohighlevel_app.service.pull_all",
        "gohighlevel_app.service.reconcile_all_deletions",
    ],
    "weekly": [
        "gohighlevel_app.service.prune_sync_log",
    ],
}

# ---------------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------------
after_install = "gohighlevel_app.install.after_install"
after_migrate = "gohighlevel_app.install.after_migrate"
before_uninstall = "gohighlevel_app.uninstall.before_uninstall"

# No fixtures. Custom fields are created by gohighlevel_app.install so that the
# app never rewrites unrelated Custom Field records on migrate.
fixtures = []

# Desk home ("/apps") is built from this list: an app without an entry has no
# tile there. Frappe core does not fall back to the installed app list.
add_to_apps_screen = [
    {
        "name": "gohighlevel_app",
        "logo": "/assets/gohighlevel_app/images/logo.svg",
        "title": "GoHighLevel",
        "route": "/app/gohighlevel-set",
    }
]
