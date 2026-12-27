"""HTTP client for the Electricity Consumption Logger Flask REST API.

This module ensures the Streamlit frontend NEVER accesses SQLite directly;
every read, write, filter, summary, and status update goes through the REST API.
"""

from __future__ import annotations

import os
from typing import Any

import requests

DEFAULT_API_URL = os.environ.get("ELECTRICITY_API_URL", "http://127.0.0.1:5000")
TIMEOUT_SECONDS = 8


class APIError(Exception):
    """Structured error raised when the REST API returns an error or is unreachable."""

    def __init__(self, message: str, details: list[str] | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or []
        self.status_code = status_code

    def formatted_messages(self) -> list[str]:
        return self.details if self.details else [self.message]


class ElectricityAPIClient:
    """Thin wrapper around the Flask REST API endpoints."""

    def __init__(self, base_url: str = DEFAULT_API_URL) -> None:
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            response = requests.request(method, url, timeout=TIMEOUT_SECONDS, **kwargs)
        except requests.exceptions.ConnectionError as exc:
            raise APIError(
                f"Cannot connect to REST API at {self.base_url}. "
                "Start the backend with: python -m backend.app",
                status_code=None,
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise APIError(
                f"Request to {url} timed out after {TIMEOUT_SECONDS}s.",
                status_code=None,
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise APIError(f"Network error: {exc}", status_code=None) from exc

        try:
            data = response.json()
        except ValueError:
            data = {"error": response.text or f"HTTP {response.status_code}"}

        if not response.ok:
            message = data.get("error") or f"Request failed with HTTP {response.status_code}"
            details = data.get("details") if isinstance(data.get("details"), list) else []
            raise APIError(message=message, details=details, status_code=response.status_code)

        return data

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/api/health")

    def list_readings(self, **params: Any) -> dict[str, Any]:
        clean_params = {k: v for k, v in params.items() if v is not None and v != ""}
        return self._request("GET", "/api/readings", params=clean_params)

    def get_reading(self, reading_id: int) -> dict[str, Any]:
        return self._request("GET", f"/api/readings/{reading_id}")

    def create_reading(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/readings", json=payload)

    def update_reading(self, reading_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PUT", f"/api/readings/{reading_id}", json=payload)

    def update_status(self, reading_id: int, status: str) -> dict[str, Any]:
        return self._request("PATCH", f"/api/readings/{reading_id}/status", json={"status": status})

    def delete_reading(self, reading_id: int) -> dict[str, Any]:
        return self._request("DELETE", f"/api/readings/{reading_id}")

    def get_summary(self) -> dict[str, Any]:
        return self._request("GET", "/api/summary")

    def list_meters(self) -> dict[str, Any]:
        return self._request("GET", "/api/meters")
