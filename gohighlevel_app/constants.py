"""Shared constants for the GoHighLevel <-> Frappe connector."""

APP_NAME = "gohighlevel_app"
MODULE = "Gohighlevel"

# ---------------------------------------------------------------------------
# Field ownership
# ---------------------------------------------------------------------------
# Fields that both systems can change. A change in either system is compared
# field by field and the configured conflict policy decides who wins.
SHARED_FIELDS = (
    "first_name",
    "last_name",
    "full_name",
    "email_id",
    "phone",
    "address_line1",
    "city",
    "state",
    "pincode",
    "country_code",
)

# Fields that only GoHighLevel is allowed to change (marketing / sales data).
# Inbound writes always win; the connector never sends these back.
GHL_OWNED_FIELDS = (
    "tags",
    "source",
    "assigned_to",
    "dnd",
)

# Fields that only Frappe is allowed to change (accounting / business data).
# These are never sent to GoHighLevel.
FRAPPE_OWNED_FIELDS = (
    "customer",
    "contact_status",
)

CONFLICT_POLICIES = ("Latest wins", "GHL wins", "Frappe wins")

SYNC_DIRECTIONS = ("Two-way", "GHL to Frappe", "Frappe to GHL")
DEFAULT_SYNC_DIRECTION = "Two-way"
DEFAULT_CONFLICT_POLICY = "Latest wins"

# ---------------------------------------------------------------------------
# Mapping tables
# ---------------------------------------------------------------------------
# GHL contact key -> Frappe Contact field
GHL_TO_CONTACT = {
    "firstName": "first_name",
    "lastName": "last_name",
    "contactName": "full_name",
    "email": "email_id",
    "phone": "phone",
    "companyName": "company_name",
}

# Frappe Contact field -> GHL contact key.
# Written out by hand on purpose: the write API calls the full name "name",
# while the read API returns "contactName". Inverting GHL_TO_CONTACT produces
# "contactName", which GoHighLevel rejects with
#   422 property contactName should not exist
CONTACT_TO_GHL = {
    "first_name": "firstName",
    "last_name": "lastName",
    "full_name": "name",
    "email_id": "email",
    "phone": "phone",
    "company_name": "companyName",
}

# GHL contact key -> Frappe Address field
GHL_TO_ADDRESS = {
    "address1": "address_line1",
    "city": "city",
    "state": "state",
    "postalCode": "pincode",
}

ADDRESS_TO_GHL = {v: k for k, v in GHL_TO_ADDRESS.items()}

# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------
MAX_LOG_PAYLOAD = 20000
# Deletions above this rate are treated as an accident, not a decision.
BULK_DELETE_LIMIT = 25
BULK_DELETE_WINDOW = 600
PAGE_SIZE = 100
REQUEST_TIMEOUT = 20
MAX_RETRIES = 3
