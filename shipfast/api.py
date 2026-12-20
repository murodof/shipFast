"""T7: client for the ShipFast partner API (mock_api/server.py)."""
from __future__ import annotations

import datetime as dt
import time

import requests

RETRY_STATUSES = {429, 500, 502, 503, 504}
RETRY_ERRORS = (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError)
MAX_DAYS_BACK = 7


class ApiError(Exception):
    """Raised for API failures. `status` is the HTTP status code, or None for a timeout/connection error."""

    def __init__(self, status, message=""):
        super().__init__(f"API error {status}: {message}")
        self.status = status


class ApiClient:
    def __init__(self, base_url, api_key, timeout=2.0, max_retries=4, backoff=0.5, sleep=time.sleep):
        """Keep every argument. Always wait with self.sleep (never time.sleep directly): tests replace it."""
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        self._rates = {}

    def get_json(self, path, params=None):
        """GET base_url + path with retries. Returns the parsed JSON body."""
        url = self.base_url + path
        headers = {"X-API-Key": self.api_key}

        for attempt in range(self.max_retries + 1):
            wait = self.backoff * 2 ** attempt
            try:
                response = requests.get(url, params=params, headers=headers, timeout=self.timeout)
            except RETRY_ERRORS as error:
                status = None
                message = str(error)
            else:
                status = response.status_code
                message = response.text[:200]
                if status == 200:
                    return response.json()
                if status not in RETRY_STATUSES:
                    raise ApiError(status, message)
                wait = _retry_after(response, default=wait)

            if attempt < self.max_retries:
                self.sleep(wait)

        raise ApiError(status, message)

    def get_rates(self, day: dt.date) -> dict:
        """Rates for `day` (or the closest earlier day that has rates, at most 7 days back). Cached."""
        for days_back in range(MAX_DAYS_BACK + 1):
            current = day - dt.timedelta(days=days_back)
            if current not in self._rates:
                try:
                    data = self.get_json("/rates", {"date": current.isoformat()})
                    self._rates[current] = data["rates"]
                except ApiError as error:
                    if error.status != 404:
                        raise
                    self._rates[current] = None
            if self._rates[current] is not None:
                return self._rates[current]
        raise ApiError(404, f"no rates for {day} or the {MAX_DAYS_BACK} days before it")

    def get_rate(self, day: dt.date, currency: str) -> float:
        """Units of `currency` per 1 USD on `day`. USD is always 1.0 (no request)."""
        if currency == "USD":
            return 1.0
        return float(self.get_rates(day)[currency])

    def get_all_customers(self) -> list:
        """Every customer, following next_page until it is null."""
        customers = []
        page = 1
        while page is not None:
            data = self.get_json("/customers", {"page": page})
            customers.extend(data["items"])
            page = data["next_page"]
        return customers


def _retry_after(response, default: float) -> float:
    try:
        return max(0.0, float(response.headers["Retry-After"]))
    except (KeyError, ValueError):
        return default
