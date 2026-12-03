"""Fix the legacy Link field left behind by the abandoned version of the app."""
from gohighlevel_app.install import repair_legacy_fields


def execute():
    repair_legacy_fields()
