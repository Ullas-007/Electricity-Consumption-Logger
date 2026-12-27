"""Input validation and business rule checks for meter readings."""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any

VALID_STATUSES = ("Recorded", "Billed")
METER_NO_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/_-]{0,29}$")
MAX_UNITS = 10_000_000.0


def parse_iso_date(value: Any, field_name: str = "Reading Date") -> tuple[str | None, str | None]:
    """Validate and normalize a date string in YYYY-MM-DD format."""
    if value is None or not isinstance(value, str):
        return None, f"{field_name} is required and must be a date in YYYY-MM-DD format."
    cleaned = value.strip()
    if not cleaned:
        return None, f"{field_name} is required."
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cleaned):
        return None, f"{field_name} must follow YYYY-MM-DD format (got '{cleaned}')."
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError:
        return None, f"{field_name} '{cleaned}' is not a valid calendar date."
    return parsed.isoformat(), None


def validate_reading_payload(
    payload: Any,
    *,
    partial: bool = False,
    existing: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Validate create/update payloads and return (cleaned_data, errors)."""
    if not isinstance(payload, dict):
        return {}, ["Request body must be a valid JSON object."]

    errors: list[str] = []
    cleaned: dict[str, Any] = {}

    # Merge existing values on partial update so all mandatory fields stay verified
    def get_value(key: str) -> Any:
        if key in payload:
            return payload[key]
        if partial and existing is not None:
            return existing.get(key)
        return None

    # 1. Meter No
    if not partial or "meter_no" in payload or existing is not None:
        raw_meter = get_value("meter_no")
        if raw_meter is None or not isinstance(raw_meter, str) or not raw_meter.strip():
            errors.append("Meter No is required and cannot be empty.")
        else:
            meter_no = raw_meter.strip().upper()
            if not METER_NO_PATTERN.match(meter_no):
                errors.append(
                    "Meter No must be 1–30 characters using letters, digits, hyphens (-), "
                    "underscores (_), or slashes (/)."
                )
            else:
                cleaned["meter_no"] = meter_no

    # 2. Owner
    if not partial or "owner" in payload or existing is not None:
        raw_owner = get_value("owner")
        if raw_owner is None or not isinstance(raw_owner, str) or not raw_owner.strip():
            errors.append("Owner is required and cannot be empty.")
        else:
            owner = re.sub(r"\s+", " ", raw_owner.strip())
            if len(owner) < 2:
                errors.append("Owner name must be at least 2 characters long.")
            elif len(owner) > 100:
                errors.append("Owner name must not exceed 100 characters.")
            else:
                cleaned["owner"] = owner

    # 3. Reading Date
    if not partial or "reading_date" in payload or existing is not None:
        raw_date = get_value("reading_date")
        iso_date, date_err = parse_iso_date(raw_date, "Reading Date")
        if date_err:
            errors.append(date_err)
        elif iso_date is not None:
            parsed = date.fromisoformat(iso_date)
            if parsed > date.today():
                errors.append(
                    f"Reading Date ({iso_date}) cannot be in the future (today is {date.today().isoformat()})."
                )
            else:
                cleaned["reading_date"] = iso_date

    # 4. Units
    if not partial or "units" in payload or existing is not None:
        raw_units = get_value("units")
        if raw_units is None or raw_units == "":
            errors.append("Units is required and cannot be empty.")
        elif isinstance(raw_units, bool):
            errors.append("Units must be a valid non-negative number.")
        else:
            try:
                units = float(raw_units)
            except (TypeError, ValueError):
                errors.append(f"Units must be a valid number (got '{raw_units}').")
            else:
                if not math.isfinite(units):
                    errors.append("Units must be a finite number.")
                elif units < 0:
                    errors.append("Units cannot be negative.")
                elif units > MAX_UNITS:
                    errors.append(f"Units cannot exceed {MAX_UNITS:,.0f}.")
                else:
                    cleaned["units"] = round(units, 2)

    # 5. Status
    if "status" in payload and payload["status"] is not None:
        raw_status = payload["status"]
        if not isinstance(raw_status, str) or raw_status.strip() not in VALID_STATUSES:
            errors.append(
                f"Status must be one of: {', '.join(VALID_STATUSES)} (got '{raw_status}')."
            )
        else:
            cleaned["status"] = raw_status.strip()
    elif partial and existing is not None:
        cleaned["status"] = existing["status"]
    else:
        cleaned["status"] = "Recorded"

    return cleaned, errors


def validate_status_value(payload: Any) -> tuple[str | None, list[str]]:
    """Validate status-only PATCH payloads."""
    if not isinstance(payload, dict):
        return None, ["Request body must be a valid JSON object."]
    raw_status = payload.get("status")
    if not isinstance(raw_status, str) or raw_status.strip() not in VALID_STATUSES:
        return None, [
            f"Status is required and must be one of: {', '.join(VALID_STATUSES)}."
        ]
    return raw_status.strip(), []


def check_reading_sequence_rule(
    units: float,
    reading_date: str,
    meter_no: str,
    prev_row: Any,
    next_row: Any,
) -> list[str]:
    """Enforce the core business rule: a reading cannot be lower than the previous one.

    Also ensures backdated/edited readings do not exceed a subsequent reading for the same meter.
    """
    errors: list[str] = []
    if prev_row is not None and units < float(prev_row["units"]):
        errors.append(
            f"Business rule violation: New reading ({units:,.2f} units) cannot be lower than "
            f"the previous reading ({float(prev_row['units']):,.2f} units) for meter "
            f"{meter_no} on {prev_row['reading_date']} (Record #{prev_row['id']})."
        )
    if next_row is not None and units > float(next_row["units"]):
        errors.append(
            f"Business rule violation: Reading ({units:,.2f} units) on {reading_date} cannot be "
            f"higher than the subsequent reading ({float(next_row['units']):,.2f} units) for meter "
            f"{meter_no} on {next_row['reading_date']} (Record #{next_row['id']})."
        )
    return errors
