"""Seeds electricity.db with realistic sample meter readings via the Flask REST API logic.

Usage:
    python seed_db.py
    python seed_db.py --reset   # Clears existing rows and re-seeds fresh data
"""

from __future__ import annotations

import argparse

from backend.app import create_app
from backend.database import get_connection, init_db

SAMPLE_READINGS = [
    # MTR-1001: Admin Block A
    ("MTR-1001", "Block A - Admin Office", "2026-08-05", 10200.0, "Billed"),
    ("MTR-1001", "Block A - Admin Office", "2026-09-05", 10840.5, "Billed"),
    ("MTR-1001", "Block A - Admin Office", "2026-10-05", 11520.0, "Billed"),
    ("MTR-1001", "Block A - Admin Office", "2026-11-05", 12195.5, "Billed"),
    ("MTR-1001", "Block A - Admin Office", "2026-12-05", 12910.0, "Recorded"),
    # MTR-1002: Computer Lab 1
    ("MTR-1002", "Computer Lab 1 - CSE", "2026-08-06", 24500.0, "Billed"),
    ("MTR-1002", "Computer Lab 1 - CSE", "2026-09-06", 25480.0, "Billed"),
    ("MTR-1002", "Computer Lab 1 - CSE", "2026-10-06", 26510.25, "Billed"),
    ("MTR-1002", "Computer Lab 1 - CSE", "2026-11-06", 27490.5, "Recorded"),
    ("MTR-1002", "Computer Lab 1 - CSE", "2026-12-06", 28560.75, "Recorded"),
    # MTR-1003: Central Library
    ("MTR-1003", "Central Library", "2026-08-07", 8120.0, "Billed"),
    ("MTR-1003", "Central Library", "2026-09-07", 8590.5, "Billed"),
    ("MTR-1003", "Central Library", "2026-10-07", 9040.0, "Billed"),
    ("MTR-1003", "Central Library", "2026-11-07", 9515.0, "Billed"),
    ("MTR-1003", "Central Library", "2026-12-07", 10025.5, "Recorded"),
    # MTR-1004: Main Cafeteria
    ("MTR-1004", "Main Cafeteria", "2026-08-08", 15300.0, "Billed"),
    ("MTR-1004", "Main Cafeteria", "2026-09-08", 16090.0, "Billed"),
    ("MTR-1004", "Main Cafeteria", "2026-10-08", 16920.5, "Recorded"),
    ("MTR-1004", "Main Cafeteria", "2026-11-08", 17750.0, "Recorded"),
    ("MTR-1004", "Main Cafeteria", "2026-12-08", 18640.0, "Recorded"),
    # MTR-1005: Research Wing
    ("MTR-1005", "Research & Innovation Wing", "2026-09-10", 4200.0, "Billed"),
    ("MTR-1005", "Research & Innovation Wing", "2026-10-10", 4820.5, "Billed"),
    ("MTR-1005", "Research & Innovation Wing", "2026-11-10", 5475.0, "Billed"),
    ("MTR-1005", "Research & Innovation Wing", "2026-12-10", 6190.25, "Recorded"),
]


def seed(reset: bool = False) -> None:
    init_db()
    with get_connection() as conn:
        existing_count = conn.execute("SELECT COUNT(*) AS cnt FROM readings").fetchone()["cnt"]
        if reset and existing_count > 0:
            conn.execute("DELETE FROM readings")
            conn.execute("DELETE FROM sqlite_sequence WHERE name = 'readings'")
            print(f"Cleared {existing_count} existing record(s).")
        elif existing_count > 0:
            print(f"Database already contains {existing_count} record(s). Use --reset to re-seed.")
            return

    # Insert strictly through the Flask REST API so all validation & rules are exercised
    app = create_app()
    client = app.test_client()
    inserted = 0
    for meter_no, owner, reading_date, units, status in SAMPLE_READINGS:
        resp = client.post(
            "/api/readings",
            json={
                "meter_no": meter_no,
                "owner": owner,
                "reading_date": reading_date,
                "units": units,
                "status": status,
            },
        )
        if resp.status_code != 201:
            raise RuntimeError(f"Failed to seed {meter_no} ({reading_date}): {resp.get_json()}")
        inserted += 1

    print(f"Successfully seeded {inserted} meter readings into electricity.db via REST API.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed electricity.db with sample meter readings.")
    parser.add_argument("--reset", action="store_true", help="Clear existing readings before seeding.")
    args = parser.parse_args()
    seed(reset=args.reset)
