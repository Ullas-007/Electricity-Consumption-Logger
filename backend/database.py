"""SQLite database layer for Electricity Consumption Logger.

All access to electricity.db is encapsulated here and called strictly
through the Flask REST API (backend/app.py).
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "electricity.db"


def get_db_path() -> Path:
    """Return the active SQLite database path (env override for testing)."""
    override = os.environ.get("ELECTRICITY_DB_PATH")
    return Path(override) if override else DEFAULT_DB_PATH


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@contextmanager
def get_connection(db_path: Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Yield a SQLite connection configured with Row factory."""
    path = db_path or get_db_path()
    conn = sqlite3.connect(str(path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    """Create tables and indexes if they do not already exist."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meter_no TEXT NOT NULL,
                owner TEXT NOT NULL,
                reading_date TEXT NOT NULL,
                units REAL NOT NULL CHECK (units >= 0),
                status TEXT NOT NULL DEFAULT 'Recorded' CHECK (status IN ('Recorded', 'Billed')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_readings_meter_date
            ON readings (meter_no, reading_date, id)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_readings_status
            ON readings (status)
            """
        )


def compute_deltas(rows: list[sqlite3.Row]) -> dict[int, dict[str, Any]]:
    """Compute previous reading and consumption delta for every record in chronological order."""
    # Group by meter_no already sorted by (meter_no, reading_date, id)
    ordered = sorted(rows, key=lambda r: (r["meter_no"], r["reading_date"], r["id"]))
    prev_by_meter: dict[str, sqlite3.Row] = {}
    enriched: dict[int, dict[str, Any]] = {}

    for row in ordered:
        meter = row["meter_no"]
        prev = prev_by_meter.get(meter)
        previous_units = float(prev["units"]) if prev is not None else None
        delta = round(float(row["units"]) - previous_units, 2) if previous_units is not None else 0.0
        item = dict(row)
        item["units"] = round(float(item["units"]), 2)
        item["previous_units"] = round(previous_units, 2) if previous_units is not None else None
        item["consumption_delta"] = delta
        enriched[int(row["id"])] = item
        prev_by_meter[meter] = row

    return enriched


def get_neighbor_readings(
    conn: sqlite3.Connection,
    meter_no: str,
    reading_date: str,
    exclude_id: int | None = None,
) -> tuple[sqlite3.Row | None, sqlite3.Row | None]:
    """Return (previous_reading, next_reading) for a meter around a given reading_date.

    On create (exclude_id is None):
      - previous: latest reading with reading_date <= target date
      - next: earliest reading with reading_date > target date
    On update (exclude_id is set):
      - previous: latest reading strictly before (reading_date, exclude_id)
      - next: earliest reading strictly after (reading_date, exclude_id)
    """
    if exclude_id is None:
        prev_row = conn.execute(
            """
            SELECT id, meter_no, owner, reading_date, units, status
            FROM readings
            WHERE meter_no = ? AND reading_date <= ?
            ORDER BY reading_date DESC, id DESC
            LIMIT 1
            """,
            (meter_no, reading_date),
        ).fetchone()
        next_row = conn.execute(
            """
            SELECT id, meter_no, owner, reading_date, units, status
            FROM readings
            WHERE meter_no = ? AND reading_date > ?
            ORDER BY reading_date ASC, id ASC
            LIMIT 1
            """,
            (meter_no, reading_date),
        ).fetchone()
    else:
        prev_row = conn.execute(
            """
            SELECT id, meter_no, owner, reading_date, units, status
            FROM readings
            WHERE meter_no = ?
              AND id != ?
              AND (reading_date < ? OR (reading_date = ? AND id < ?))
            ORDER BY reading_date DESC, id DESC
            LIMIT 1
            """,
            (meter_no, exclude_id, reading_date, reading_date, exclude_id),
        ).fetchone()
        next_row = conn.execute(
            """
            SELECT id, meter_no, owner, reading_date, units, status
            FROM readings
            WHERE meter_no = ?
              AND id != ?
              AND (reading_date > ? OR (reading_date = ? AND id > ?))
            ORDER BY reading_date ASC, id ASC
            LIMIT 1
            """,
            (meter_no, exclude_id, reading_date, reading_date, exclude_id),
        ).fetchone()

    return prev_row, next_row


def row_to_dict(row: sqlite3.Row, enriched_map: dict[int, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Convert a SQLite row into a JSON-serializable dict."""
    if enriched_map is not None and int(row["id"]) in enriched_map:
        return enriched_map[int(row["id"])]
    item = dict(row)
    item["units"] = round(float(item["units"]), 2)
    return item
