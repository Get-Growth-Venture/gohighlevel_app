"""Unit tests for the pure mapping layer (no Frappe required).

Run with:  python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gohighlevel_app import mapper  # noqa: E402


GHL_CONTACT = {
    "id": "abc123",
    "locationId": "loc1",
    "firstName": "Heidi",
    "lastName": "Smith",
    "contactName": "Heidi Smith",
    "email": "Heidi@Example.COM",
    "phone": "+1 (250) 555-0100",
    "companyName": "Gott Energy",
    "address1": "12 Main St",
    "city": "Prince George",
    "state": "BC",
    "postalCode": "V2L 1A1",
    "country": "CA",
    "dateUpdated": "2026-12-01T10:00:00.000Z",
}


class TestGhlToContact(unittest.TestCase):
    def test_maps_core_fields(self):
        values = mapper.ghl_to_contact(GHL_CONTACT)
        self.assertEqual(values["first_name"], "Heidi")
        self.assertEqual(values["last_name"], "Smith")
        self.assertEqual(values["email_id"], "Heidi@Example.COM")
        self.assertEqual(values["custom_gohighlevel_contact_id"], "abc123")
        self.assertEqual(values["custom_custom_gohighlevel_locationid"], "loc1")

    def test_drops_empty_values(self):
        values = mapper.ghl_to_contact({"id": "x", "firstName": "A", "lastName": None})
        self.assertNotIn("last_name", values)

    def test_derives_full_name(self):
        values = mapper.ghl_to_contact({"id": "x", "firstName": "Ada", "lastName": "Lovelace"})
        self.assertEqual(values["full_name"], "Ada Lovelace")

    def test_address_mapping(self):
        addr = mapper.ghl_to_address(GHL_CONTACT)
        self.assertEqual(addr["address_line1"], "12 Main St")
        self.assertEqual(addr["pincode"], "V2L 1A1")
        self.assertEqual(addr["country_code"], "CA")
        self.assertEqual(addr["custom_ghl_contact_id"], "abc123")


class TestFrappeToGhl(unittest.TestCase):
    def test_never_sends_empty_strings(self):
        """The old app sent '' and wiped GHL values. Empty must be omitted."""
        payload = mapper.contact_to_ghl(
            {"first_name": "Heidi", "last_name": "", "email_id": None, "phone": "  "}
        )
        self.assertEqual(payload, {"firstName": "Heidi"})
        self.assertNotIn("lastName", payload)
        self.assertNotIn("email", payload)

    def test_full_name_is_sent_as_name_not_contact_name(self):
        """The write API rejects "contactName"; it only accepts "name"."""
        payload = mapper.contact_to_ghl({"full_name": "Heidi Smith"})
        self.assertEqual(payload.get("name"), "Heidi Smith")
        self.assertNotIn("contactName", payload)

    def test_includes_address_and_country(self):
        payload = mapper.contact_to_ghl(
            {"first_name": "A"},
            {"address_line1": "1 Road", "city": "Victoria", "country_code": "ca"},
        )
        self.assertEqual(payload["address1"], "1 Road")
        self.assertEqual(payload["city"], "Victoria")
        self.assertEqual(payload["country"], "CA")


class TestNormalisation(unittest.TestCase):
    def test_phone_formatting_is_irrelevant(self):
        self.assertTrue(mapper.values_equal("phone", "+1 (250) 555-0100", "12505550100"))

    def test_email_case_is_irrelevant(self):
        self.assertTrue(mapper.values_equal("email_id", "A@B.COM", "a@b.com"))

    def test_different_values_are_not_equal(self):
        self.assertFalse(mapper.values_equal("first_name", "Heidi", "Heidi S"))

    def test_whitespace_is_collapsed(self):
        self.assertTrue(mapper.values_equal("full_name", "Heidi   Smith", "Heidi Smith"))


class TestHashing(unittest.TestCase):
    def test_hash_is_stable_and_key_order_independent(self):
        a = mapper.payload_hash({"a": "1", "b": 2})
        b = mapper.payload_hash({"b": 2, "a": "1"})
        self.assertEqual(a, b)

    def test_hash_ignores_cosmetic_differences(self):
        self.assertEqual(
            mapper.payload_hash({"phone": "+1 (250) 555-0100"}),
            mapper.payload_hash({"phone": "12505550100"}),
        )

    def test_hash_detects_real_change(self):
        self.assertNotEqual(
            mapper.payload_hash({"first_name": "A"}), mapper.payload_hash({"first_name": "B"})
        )


class TestConflictResolution(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
        self.local = {"first_name": "Old", "phone": "111"}
        self.incoming = {"first_name": "New", "phone": "111"}

    def test_unchanged_fields_are_not_written(self):
        to_write, conflicts = mapper.resolve_conflicts(
            self.local, self.incoming, self.now, self.now, "Latest wins"
        )
        self.assertNotIn("phone", to_write)
        self.assertEqual([c["field"] for c in conflicts], ["first_name"])

    def test_latest_wins_incoming_newer(self):
        to_write, _ = mapper.resolve_conflicts(
            self.local, self.incoming, self.now - timedelta(hours=1), self.now, "Latest wins"
        )
        self.assertEqual(to_write["first_name"], "New")

    def test_latest_wins_local_newer(self):
        to_write, conflicts = mapper.resolve_conflicts(
            self.local, self.incoming, self.now, self.now - timedelta(hours=1), "Latest wins"
        )
        self.assertNotIn("first_name", to_write)
        self.assertEqual(conflicts[0]["winner"], "Frappe")

    def test_tie_goes_to_ghl(self):
        to_write, _ = mapper.resolve_conflicts(
            self.local, self.incoming, self.now, self.now, "Latest wins"
        )
        self.assertEqual(to_write["first_name"], "New")

    def test_ghl_wins_policy_ignores_timestamps(self):
        to_write, _ = mapper.resolve_conflicts(
            self.local, self.incoming, self.now, self.now - timedelta(days=5), "GHL wins"
        )
        self.assertEqual(to_write["first_name"], "New")

    def test_frappe_wins_policy_never_overwrites(self):
        to_write, conflicts = mapper.resolve_conflicts(
            self.local, self.incoming, self.now - timedelta(days=5), self.now, "Frappe wins"
        )
        self.assertEqual(to_write, {})
        self.assertEqual(conflicts[0]["winner"], "Frappe")

    def test_empty_local_is_filled_even_under_frappe_wins(self):
        """A blank field is a gap, not a preference: it must always be filled."""
        local = {"phone": ""}
        incoming = {"phone": "+1 604 555 0100"}
        to_write, conflicts = mapper.resolve_conflicts(
            local, incoming, datetime(2026, 12, 2, tzinfo=timezone.utc),
            datetime(2026, 12, 1, tzinfo=timezone.utc), "Frappe wins"
        )
        self.assertEqual(to_write["phone"], "+1 604 555 0100")
        self.assertEqual(conflicts[0]["reason"], "local empty")

    def test_missing_timestamp_falls_back_to_ghl(self):
        to_write, _ = mapper.resolve_conflicts(self.local, self.incoming, None, None, "Latest wins")
        self.assertEqual(to_write["first_name"], "New")


class TestDatetimeParsing(unittest.TestCase):
    def test_parses_z_suffix(self):
        parsed = mapper.parse_ghl_datetime("2026-12-01T10:00:00.000Z")
        self.assertEqual(parsed, datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc))

    def test_returns_none_for_garbage(self):
        self.assertIsNone(mapper.parse_ghl_datetime("not a date"))
        self.assertIsNone(mapper.parse_ghl_datetime(None))


class TestNameCleanup(unittest.TestCase):
    """GoHighLevel often repeats the first name inside lastName."""

    def test_last_name_repeating_first_is_trimmed(self):
        self.assertEqual(
            mapper.split_full_name("Heidi", "Heidi Smith", "Heidi Smith"), ("Heidi", "Smith")
        )

    def test_missing_last_name_is_derived_from_full_name(self):
        self.assertEqual(
            mapper.split_full_name("Ada", "", "Ada Lovelace"), ("Ada", "Lovelace")
        )

    def test_clean_names_are_untouched(self):
        self.assertEqual(
            mapper.split_full_name("Heidi", "Smith", "Heidi Smith"), ("Heidi", "Smith")
        )

    def test_single_word_name(self):
        self.assertEqual(mapper.split_full_name("", "", "Cher"), ("", "Cher"))

    def test_name_is_cleaned_while_mapping(self):
        values = mapper.ghl_to_contact(
            {"id": "x", "firstName": "Heidi", "lastName": "Heidi Smith", "contactName": "Heidi Smith"}
        )
        self.assertEqual(values["last_name"], "Smith")


class TestMarketingFields(unittest.TestCase):
    def test_tags_are_joined(self):
        values = mapper.ghl_to_contact({"id": "x", "tags": ["vip", "2026"]})
        self.assertEqual(values["custom_ghl_tags"], "vip, 2026")

    def test_source_is_mapped(self):
        values = mapper.ghl_to_contact({"id": "x", "source": "Facebook"})
        self.assertEqual(values["custom_ghl_source"], "Facebook")

    def test_profile_photo_becomes_contact_image(self):
        values = mapper.ghl_to_contact({"id": "x", "profilePhoto": "https://img/x.png"})
        self.assertEqual(values["image"], "https://img/x.png")

    def test_additional_emails_are_collected_and_deduplicated(self):
        emails = mapper._collect_emails(
            {
                "email": "A@B.com",
                "additionalEmails": [{"email": "c@d.com"}, {"email": "a@b.com"}],
            }
        )
        self.assertEqual(emails, ["a@b.com", "c@d.com"])

    def test_an_empty_incoming_value_never_erases_local_data(self):
        """A partial GHL payload must not blank a contact we already know."""
        to_write, conflicts = mapper.resolve_conflicts(
            {"first_name": "David", "email_id": "d@x.com", "phone": "18165550100"},
            {"first_name": None, "email_id": "", "phone": None},
            None,
            None,
            "GHL wins",
        )
        self.assertEqual(to_write, {})
        self.assertEqual(conflicts, [])

    def test_name_case_is_not_a_change(self):
        self.assertTrue(mapper.values_equal("full_name", "David Cooley", "david cooley"))
        to_write, conflicts = mapper.resolve_conflicts(
            {"full_name": "david cooley"},
            {"full_name": "David Cooley"},
            None,
            None,
            "Latest wins",
        )
        self.assertEqual(to_write, {})
        self.assertEqual(conflicts, [])

    def test_a_real_change_still_wins(self):
        to_write, conflicts = mapper.resolve_conflicts(
            {"phone": "18165550100"},
            {"phone": "18165559999"},
            None,
            None,
            "GHL wins",
        )
        self.assertEqual(to_write["phone"], "18165559999")
        self.assertEqual(len(conflicts), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
