"""Minimal GoHighLevel API v2 client.

Only the endpoints this connector needs, with retries and readable errors.
No third party SDK: the API is a plain REST/JSON service.
"""

from __future__ import annotations

import time

import requests

from .constants import MAX_RETRIES, PAGE_SIZE, REQUEST_TIMEOUT

DEFAULT_BASE_URL = "https://services.leadconnectorhq.com"
API_VERSION = "2021-07-28"


class GHLAPIError(Exception):
    """Raised when GoHighLevel returns an error we cannot recover from."""

    def __init__(self, message: str, status: int | None = None, body: str = ""):
        super().__init__(message)
        self.status = status
        self.body = body


class GHLClient:
    def __init__(self, token: str, timeout: int = REQUEST_TIMEOUT, base_url: str | None = None):
        if not token:
            raise GHLAPIError("GoHighLevel private integration token is empty")
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Version": API_VERSION,
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )

    # -- transport ---------------------------------------------------------
    def _request(self, method: str, path: str, **kwargs) -> dict:
        url = f"{self.base_url}{path}"
        last_error: Exception | None = None

        for attempt in range(MAX_RETRIES):
            try:
                response = self.session.request(method, url, timeout=self.timeout, **kwargs)
            except requests.RequestException as exc:
                last_error = exc
                if attempt == MAX_RETRIES - 1:
                    break
                time.sleep(2**attempt)
                continue

            if response.status_code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES - 1:
                time.sleep(2**attempt)
                continue

            if response.status_code == 404:
                raise GHLAPIError(f"{method} {path} not found", 404, response.text[:400])

            if response.status_code >= 400:
                raise GHLAPIError(
                    f"{method} {path} failed with {response.status_code}",
                    response.status_code,
                    response.text[:400],
                )

            if not response.content:
                return {}
            try:
                return response.json()
            except ValueError:
                return {}

        raise GHLAPIError(f"{method} {path} failed: {last_error}")

    # -- contacts ----------------------------------------------------------
    def get_contact(self, contact_id: str) -> dict:
        return self._request("GET", f"/contacts/{contact_id}").get("contact", {}) or {}

    def create_contact(self, body: dict) -> dict:
        return self._request("POST", "/contacts/", json=body).get("contact", {}) or {}

    def update_contact(self, contact_id: str, body: dict) -> dict:
        payload = self._request("PUT", f"/contacts/{contact_id}", json=body)
        contact = payload.get("contact")
        if contact:
            return contact
        # Some responses only acknowledge the update; fetch the fresh record.
        return self.get_contact(contact_id)

    def delete_contact(self, contact_id: str) -> dict:
        return self._request("DELETE", f"/contacts/{contact_id}")

    def list_contacts(
        self,
        location_id: str,
        limit: int = PAGE_SIZE,
        start_after=None,
        start_after_id=None,
    ) -> dict:
        params = {"locationId": location_id, "limit": limit}
        if start_after:
            params["startAfter"] = start_after
        if start_after_id:
            params["startAfterId"] = start_after_id
        return self._request("GET", "/contacts/", params=params)

    def iter_contacts(self, location_id: str, page_size: int = PAGE_SIZE):
        """Yield every contact of a location, following the cursor pagination."""
        start_after = None
        start_after_id = None
        seen = 0

        while True:
            page = self.list_contacts(location_id, page_size, start_after, start_after_id)
            contacts = page.get("contacts") or []
            for contact in contacts:
                seen += 1
                yield contact

            meta = page.get("meta") or {}
            next_url = meta.get("nextPageUrl")
            next_after = meta.get("startAfter")
            next_after_id = meta.get("startAfterId")

            if not next_url or not contacts:
                break
            if next_after == start_after and next_after_id == start_after_id:
                break

            start_after = next_after
            start_after_id = next_after_id

            if meta.get("total") and seen >= int(meta["total"]):
                break
