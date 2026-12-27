"""Flask REST API server for Electricity Consumption Logger.

Run with:
    python -m backend.app
Default address: http://127.0.0.1:5000
"""

from __future__ import annotations

import os
import sqlite3
from collections import defaultdict
from typing import Any

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from backend.database import (
    compute_deltas,
    get_connection,
    get_db_path,
    get_neighbor_readings,
    init_db,
    utc_now_iso,
)
from backend.validation import (
    VALID_STATUSES,
    check_reading_sequence_rule,
    parse_iso_date,
    validate_reading_payload,
    validate_status_value,
)

SORT_FIELDS = {
    "id": "id",
    "meter_no": "meter_no",
    "owner": "owner",
    "reading_date": "reading_date",
    "units": "units",
    "status": "status",
    "consumption_delta": "consumption_delta",
}


def create_app(db_path: str | None = None) -> Flask:
    """Application factory for the Flask REST API."""
    app = Flask(__name__)
    if db_path:
        os.environ["ELECTRICITY_DB_PATH"] = db_path
    init_db()

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,PATCH,DELETE,OPTIONS"
        return response

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        return (
            jsonify(
                {
                    "error": exc.name,
                    "details": [exc.description],
                }
            ),
            exc.code or 500,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception):
        return (
            jsonify(
                {
                    "error": "Internal Server Error",
                    "details": [str(exc)],
                }
            ),
            500,
        )

    def _get_json_body() -> tuple[Any, Any]:
        data = request.get_json(silent=True)
        if data is None:
            return None, (
                jsonify(
                    {
                        "error": "Invalid JSON",
                        "details": ["Request body must be valid JSON with Content-Type: application/json."],
                    }
                ),
                400,
            )
        return data, None

    @app.route("/api/health", methods=["GET"])
    def health():
        with get_connection() as conn:
            total = conn.execute("SELECT COUNT(*) AS cnt FROM readings").fetchone()["cnt"]
        return jsonify(
            {
                "status": "ok",
                "service": "Electricity Consumption Logger API",
                "database": str(get_db_path().name),
                "total_readings": total,
            }
        )

    @app.route("/api/readings", methods=["GET"])
    def list_readings():
        q = (request.args.get("q") or "").strip()
        meter_no = (request.args.get("meter_no") or "").strip()
        owner = (request.args.get("owner") or "").strip()
        status = (request.args.get("status") or "").strip()
        date_from = (request.args.get("date_from") or "").strip()
        date_to = (request.args.get("date_to") or "").strip()
        min_units_raw = (request.args.get("min_units") or "").strip()
        max_units_raw = (request.args.get("max_units") or "").strip()
        sort_by = (request.args.get("sort_by") or "reading_date").strip()
        sort_order = (request.args.get("sort_order") or "desc").strip().lower()

        errors: list[str] = []
        if status and status not in VALID_STATUSES:
            errors.append(f"Invalid status filter '{status}'. Allowed: {', '.join(VALID_STATUSES)}.")
        if date_from:
            iso_from, err = parse_iso_date(date_from, "date_from")
            if err:
                errors.append(err)
            else:
                date_from = iso_from or ""
        if date_to:
            iso_to, err = parse_iso_date(date_to, "date_to")
            if err:
                errors.append(err)
            else:
                date_to = iso_to or ""
        if date_from and date_to and date_from > date_to:
            errors.append("date_from cannot be later than date_to.")

        min_units: float | None = None
        max_units: float | None = None
        if min_units_raw:
            try:
                min_units = float(min_units_raw)
            except ValueError:
                errors.append(f"min_units must be a valid number (got '{min_units_raw}').")
        if max_units_raw:
            try:
                max_units = float(max_units_raw)
            except ValueError:
                errors.append(f"max_units must be a valid number (got '{max_units_raw}').")
        if min_units is not None and max_units is not None and min_units > max_units:
            errors.append("min_units cannot be greater than max_units.")

        if sort_by not in SORT_FIELDS:
            errors.append(f"Invalid sort_by '{sort_by}'. Allowed: {', '.join(SORT_FIELDS)}.")
        if sort_order not in ("asc", "desc"):
            errors.append("sort_order must be 'asc' or 'desc'.")

        if errors:
            return jsonify({"error": "Invalid query parameters", "details": errors}), 400

        with get_connection() as conn:
            all_rows = conn.execute(
                "SELECT * FROM readings ORDER BY meter_no ASC, reading_date ASC, id ASC"
            ).fetchall()

        enriched_map = compute_deltas(all_rows)
        items = list(enriched_map.values())

        # Apply search & filters
        if q:
            q_low = q.lower()
            items = [
                r
                for r in items
                if q_low in str(r["id"]).lower()
                or q_low in r["meter_no"].lower()
                or q_low in r["owner"].lower()
                or q_low in r["reading_date"].lower()
                or q_low in str(r["units"]).lower()
                or q_low in r["status"].lower()
            ]
        if meter_no:
            m_low = meter_no.lower()
            items = [r for r in items if m_low in r["meter_no"].lower()]
        if owner:
            o_low = owner.lower()
            items = [r for r in items if o_low in r["owner"].lower()]
        if status:
            items = [r for r in items if r["status"] == status]
        if date_from:
            items = [r for r in items if r["reading_date"] >= date_from]
        if date_to:
            items = [r for r in items if r["reading_date"] <= date_to]
        if min_units is not None:
            items = [r for r in items if float(r["units"]) >= min_units]
        if max_units is not None:
            items = [r for r in items if float(r["units"]) <= max_units]

        reverse = sort_order == "desc"
        sort_key_col = SORT_FIELDS[sort_by]
        if sort_key_col in ("units", "consumption_delta", "id"):
            items.sort(key=lambda r: (float(r[sort_key_col]), r["id"]), reverse=reverse)
        else:
            items.sort(key=lambda r: (str(r[sort_key_col]).lower(), r["id"]), reverse=reverse)

        return jsonify({"readings": items, "count": len(items)})

    @app.route("/api/readings/<int:reading_id>", methods=["GET"])
    def get_reading(reading_id: int):
        with get_connection() as conn:
            all_rows = conn.execute(
                "SELECT * FROM readings ORDER BY meter_no ASC, reading_date ASC, id ASC"
            ).fetchall()
        enriched_map = compute_deltas(all_rows)
        record = enriched_map.get(reading_id)
        if record is None:
            return (
                jsonify(
                    {
                        "error": "Not Found",
                        "details": [f"Meter reading #{reading_id} was not found."],
                    }
                ),
                404,
            )
        return jsonify(record)

    @app.route("/api/readings", methods=["POST"])
    def create_reading():
        payload, err_resp = _get_json_body()
        if err_resp:
            return err_resp

        cleaned, errors = validate_reading_payload(payload, partial=False)
        if errors:
            return jsonify({"error": "Validation failed", "details": errors}), 400

        with get_connection() as conn:
            prev_row, next_row = get_neighbor_readings(
                conn,
                cleaned["meter_no"],
                cleaned["reading_date"],
                exclude_id=None,
            )
            rule_errors = check_reading_sequence_rule(
                cleaned["units"],
                cleaned["reading_date"],
                cleaned["meter_no"],
                prev_row,
                next_row,
            )
            if rule_errors:
                return (
                    jsonify({"error": "Business rule violation", "details": rule_errors}),
                    400,
                )

            now = utc_now_iso()
            cursor = conn.execute(
                """
                INSERT INTO readings (meter_no, owner, reading_date, units, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cleaned["meter_no"],
                    cleaned["owner"],
                    cleaned["reading_date"],
                    cleaned["units"],
                    cleaned["status"],
                    now,
                    now,
                ),
            )
            new_id = int(cursor.lastrowid)
            all_rows = conn.execute(
                "SELECT * FROM readings ORDER BY meter_no ASC, reading_date ASC, id ASC"
            ).fetchall()

        enriched = compute_deltas(all_rows)
        return jsonify(enriched[new_id]), 201

    @app.route("/api/readings/<int:reading_id>", methods=["PUT"])
    def update_reading(reading_id: int):
        payload, err_resp = _get_json_body()
        if err_resp:
            return err_resp

        with get_connection() as conn:
            existing_row = conn.execute(
                "SELECT * FROM readings WHERE id = ?",
                (reading_id,),
            ).fetchone()
            if existing_row is None:
                return (
                    jsonify(
                        {
                            "error": "Not Found",
                            "details": [f"Meter reading #{reading_id} was not found."],
                        }
                    ),
                    404,
                )

            cleaned, errors = validate_reading_payload(
                payload,
                partial=True,
                existing=dict(existing_row),
            )
            if errors:
                return jsonify({"error": "Validation failed", "details": errors}), 400

            prev_row, next_row = get_neighbor_readings(
                conn,
                cleaned["meter_no"],
                cleaned["reading_date"],
                exclude_id=reading_id,
            )
            rule_errors = check_reading_sequence_rule(
                cleaned["units"],
                cleaned["reading_date"],
                cleaned["meter_no"],
                prev_row,
                next_row,
            )
            if rule_errors:
                return (
                    jsonify({"error": "Business rule violation", "details": rule_errors}),
                    400,
                )

            now = utc_now_iso()
            conn.execute(
                """
                UPDATE readings
                SET meter_no = ?, owner = ?, reading_date = ?, units = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    cleaned["meter_no"],
                    cleaned["owner"],
                    cleaned["reading_date"],
                    cleaned["units"],
                    cleaned["status"],
                    now,
                    reading_id,
                ),
            )
            all_rows = conn.execute(
                "SELECT * FROM readings ORDER BY meter_no ASC, reading_date ASC, id ASC"
            ).fetchall()

        enriched = compute_deltas(all_rows)
        return jsonify(enriched[reading_id]), 200

    @app.route("/api/readings/<int:reading_id>/status", methods=["PATCH"])
    def update_reading_status(reading_id: int):
        payload, err_resp = _get_json_body()
        if err_resp:
            return err_resp

        new_status, errors = validate_status_value(payload)
        if errors:
            return jsonify({"error": "Validation failed", "details": errors}), 400

        with get_connection() as conn:
            existing_row = conn.execute(
                "SELECT * FROM readings WHERE id = ?",
                (reading_id,),
            ).fetchone()
            if existing_row is None:
                return (
                    jsonify(
                        {
                            "error": "Not Found",
                            "details": [f"Meter reading #{reading_id} was not found."],
                        }
                    ),
                    404,
                )
            conn.execute(
                "UPDATE readings SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, utc_now_iso(), reading_id),
            )
            all_rows = conn.execute(
                "SELECT * FROM readings ORDER BY meter_no ASC, reading_date ASC, id ASC"
            ).fetchall()

        enriched = compute_deltas(all_rows)
        return jsonify(enriched[reading_id]), 200

    @app.route("/api/readings/<int:reading_id>", methods=["DELETE"])
    def delete_reading(reading_id: int):
        with get_connection() as conn:
            existing_row = conn.execute(
                "SELECT * FROM readings WHERE id = ?",
                (reading_id,),
            ).fetchone()
            if existing_row is None:
                return (
                    jsonify(
                        {
                            "error": "Not Found",
                            "details": [f"Meter reading #{reading_id} was not found."],
                        }
                    ),
                    404,
                )
            conn.execute("DELETE FROM readings WHERE id = ?", (reading_id,))
        return jsonify({"message": f"Meter reading #{reading_id} deleted successfully.", "id": reading_id}), 200

    @app.route("/api/summary", methods=["GET"])
    def summary():
        with get_connection() as conn:
            all_rows = conn.execute(
                "SELECT * FROM readings ORDER BY meter_no ASC, reading_date ASC, id ASC"
            ).fetchall()

        enriched_items = list(compute_deltas(all_rows).values())
        by_status = {status: 0 for status in VALID_STATUSES}
        consumption_by_status = {status: 0.0 for status in VALID_STATUSES}
        total_consumed = 0.0
        unique_owners: set[str] = set()
        meter_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        monthly_totals: dict[str, dict[str, float]] = defaultdict(
            lambda: {"Recorded": 0.0, "Billed": 0.0, "total_delta": 0.0, "count": 0}
        )

        latest_date: str | None = None
        for item in enriched_items:
            status = item["status"]
            delta = max(0.0, float(item["consumption_delta"]))
            by_status[status] = by_status.get(status, 0) + 1
            consumption_by_status[status] = round(consumption_by_status.get(status, 0.0) + delta, 2)
            total_consumed += delta
            unique_owners.add(item["owner"])
            meter_groups[item["meter_no"]].append(item)

            month = item["reading_date"][:7]
            monthly_totals[month][status] = round(monthly_totals[month][status] + delta, 2)
            monthly_totals[month]["total_delta"] = round(monthly_totals[month]["total_delta"] + delta, 2)
            monthly_totals[month]["count"] += 1

            if latest_date is None or item["reading_date"] > latest_date:
                latest_date = item["reading_date"]

        meter_breakdown = []
        for meter_no, records in sorted(meter_groups.items()):
            records_sorted = sorted(records, key=lambda r: (r["reading_date"], r["id"]))
            latest = records_sorted[-1]
            meter_consumed = round(sum(max(0.0, float(r["consumption_delta"])) for r in records_sorted), 2)
            meter_breakdown.append(
                {
                    "meter_no": meter_no,
                    "owner": latest["owner"],
                    "latest_date": latest["reading_date"],
                    "latest_units": latest["units"],
                    "latest_status": latest["status"],
                    "reading_count": len(records_sorted),
                    "recorded_count": sum(1 for r in records_sorted if r["status"] == "Recorded"),
                    "billed_count": sum(1 for r in records_sorted if r["status"] == "Billed"),
                    "total_consumption": meter_consumed,
                }
            )

        monthly_trend = [
            {
                "month": month,
                "recorded_consumption": vals["Recorded"],
                "billed_consumption": vals["Billed"],
                "total_consumption": vals["total_delta"],
                "reading_count": int(vals["count"]),
            }
            for month, vals in sorted(monthly_totals.items())
        ]

        return jsonify(
            {
                "total_readings": len(enriched_items),
                "by_status": by_status,
                "total_units_consumed": round(total_consumed, 2),
                "consumption_by_status": consumption_by_status,
                "unique_meters": len(meter_groups),
                "unique_owners": len(unique_owners),
                "latest_reading_date": latest_date,
                "meter_breakdown": meter_breakdown,
                "monthly_trend": monthly_trend,
            }
        )

    @app.route("/api/meters", methods=["GET"])
    def list_meters():
        with get_connection() as conn:
            all_rows = conn.execute(
                "SELECT * FROM readings ORDER BY meter_no ASC, reading_date ASC, id ASC"
            ).fetchall()

        meters: dict[str, dict[str, Any]] = {}
        for row in all_rows:
            meters[row["meter_no"]] = {
                "meter_no": row["meter_no"],
                "owner": row["owner"],
                "latest_reading_date": row["reading_date"],
                "latest_units": round(float(row["units"]), 2),
                "latest_status": row["status"],
            }
        return jsonify({"meters": list(meters.values())})

    return app


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("API_HOST", "127.0.0.1")
    port = int(os.environ.get("API_PORT", "5000"))
    app.run(host=host, port=port, debug=False)
