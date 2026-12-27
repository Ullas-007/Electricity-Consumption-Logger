"""Automated unit & integration tests for Electricity Consumption Logger REST API."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from backend.app import create_app


class TestElectricityAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "test_electricity.db")
        os.environ["ELECTRICITY_DB_PATH"] = self.db_path
        self.app = create_app(db_path=self.db_path)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        os.environ.pop("ELECTRICITY_DB_PATH", None)
        self.temp_dir.cleanup()

    def _create(self, **overrides):
        payload = {
            "meter_no": "MTR-101",
            "owner": "Admin Block",
            "reading_date": "2026-10-01",
            "units": 1000.0,
            "status": "Recorded",
        }
        payload.update(overrides)
        return self.client.post("/api/readings", json=payload)

    def test_health_endpoint(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["total_readings"], 0)

    def test_crud_lifecycle_and_delta_calculation(self):
        # Create first reading
        r1 = self._create(meter_no="mtr-101", units=1000.5, reading_date="2026-10-01")
        self.assertEqual(r1.status_code, 201)
        d1 = r1.get_json()
        self.assertEqual(d1["meter_no"], "MTR-101")
        self.assertEqual(d1["consumption_delta"], 0.0)
        self.assertIsNone(d1["previous_units"])

        # Create second reading
        r2 = self._create(meter_no="MTR-101", units=1250.75, reading_date="2026-11-01")
        self.assertEqual(r2.status_code, 201)
        d2 = r2.get_json()
        self.assertEqual(d2["previous_units"], 1000.5)
        self.assertEqual(d2["consumption_delta"], 250.25)

        # Read single
        get_resp = self.client.get(f"/api/readings/{d2['id']}")
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.get_json()["units"], 1250.75)

        # Update status via PATCH
        patch_resp = self.client.patch(f"/api/readings/{d2['id']}/status", json={"status": "Billed"})
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.get_json()["status"], "Billed")

        # Update record via PUT
        put_resp = self.client.put(
            f"/api/readings/{d2['id']}",
            json={"units": 1300.0, "owner": "Admin Block - North"},
        )
        self.assertEqual(put_resp.status_code, 200)
        self.assertEqual(put_resp.get_json()["units"], 1300.0)
        self.assertEqual(put_resp.get_json()["owner"], "Admin Block - North")
        self.assertEqual(put_resp.get_json()["consumption_delta"], 299.5)

        # Delete record
        del_resp = self.client.delete(f"/api/readings/{d2['id']}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(self.client.get(f"/api/readings/{d2['id']}").status_code, 404)

    def test_business_rule_rejects_lower_new_reading(self):
        self._create(meter_no="MTR-200", reading_date="2026-10-10", units=500.0)
        bad = self._create(meter_no="MTR-200", reading_date="2026-11-10", units=499.99)
        self.assertEqual(bad.status_code, 400)
        body = bad.get_json()
        self.assertEqual(body["error"], "Business rule violation")
        self.assertIn("cannot be lower than the previous reading", body["details"][0])

    def test_business_rule_allows_equal_reading(self):
        self._create(meter_no="MTR-200", reading_date="2026-10-10", units=500.0)
        eq = self._create(meter_no="MTR-200", reading_date="2026-11-10", units=500.0)
        self.assertEqual(eq.status_code, 201)
        self.assertEqual(eq.get_json()["consumption_delta"], 0.0)

    def test_business_rule_applies_to_backdated_and_edit(self):
        r1 = self._create(meter_no="MTR-300", reading_date="2026-09-01", units=100.0).get_json()
        r2 = self._create(meter_no="MTR-300", reading_date="2026-11-01", units=300.0).get_json()

        # Backdated entry higher than subsequent reading should fail
        bad_back = self._create(meter_no="MTR-300", reading_date="2026-10-01", units=350.0)
        self.assertEqual(bad_back.status_code, 400)
        self.assertIn("subsequent reading", bad_back.get_json()["details"][0])

        # Valid backdated entry succeeds
        good_back = self._create(meter_no="MTR-300", reading_date="2026-10-01", units=200.0)
        self.assertEqual(good_back.status_code, 201)

        # Editing r1 above middle entry fails
        bad_edit = self.client.put(f"/api/readings/{r1['id']}", json={"units": 250.0})
        self.assertEqual(bad_edit.status_code, 400)

        # Editing r2 below middle entry fails
        bad_edit2 = self.client.put(f"/api/readings/{r2['id']}", json={"units": 150.0})
        self.assertEqual(bad_edit2.status_code, 400)

    def test_business_rule_is_per_meter(self):
        self._create(meter_no="MTR-A", reading_date="2026-10-01", units=9000.0)
        other = self._create(meter_no="MTR-B", reading_date="2026-10-02", units=100.0)
        self.assertEqual(other.status_code, 201)

    def test_validation_rejects_empty_and_invalid_values(self):
        resp = self.client.post(
            "/api/readings",
            json={
                "meter_no": "   ",
                "owner": "",
                "reading_date": "2026-02-30",
                "units": -10,
                "status": "Paid",
            },
        )
        self.assertEqual(resp.status_code, 400)
        details = " ".join(resp.get_json()["details"])
        self.assertIn("Meter No", details)
        self.assertIn("Owner", details)
        self.assertIn("not a valid calendar date", details)
        self.assertIn("negative", details)
        self.assertIn("Status", details)

        # Non-numeric units & future date
        resp2 = self._create(units="abc", reading_date="2099-01-01")
        self.assertEqual(resp2.status_code, 400)
        details2 = " ".join(resp2.get_json()["details"])
        self.assertIn("valid number", details2)
        self.assertIn("future", details2)

        # Boolean units rejected
        resp3 = self._create(units=True)
        self.assertEqual(resp3.status_code, 400)

        # Malformed JSON body rejected
        resp4 = self.client.post("/api/readings", data="not json", content_type="application/json")
        self.assertEqual(resp4.status_code, 400)

    def test_search_filter_sort_and_summary(self):
        self._create(meter_no="MTR-10", owner="Library", reading_date="2026-10-01", units=100.0, status="Billed")
        self._create(meter_no="MTR-10", owner="Library", reading_date="2026-11-01", units=250.0, status="Recorded")
        self._create(meter_no="MTR-20", owner="Cafeteria", reading_date="2026-11-05", units=500.0, status="Billed")

        # Filter by status
        res_billed = self.client.get("/api/readings?status=Billed").get_json()
        self.assertEqual(res_billed["count"], 2)

        # Global search
        res_search = self.client.get("/api/readings?q=cafeteria").get_json()
        self.assertEqual(res_search["count"], 1)
        self.assertEqual(res_search["readings"][0]["meter_no"], "MTR-20")

        # Units & date range filter
        res_units = self.client.get("/api/readings?min_units=200&max_units=400").get_json()
        self.assertEqual(res_units["count"], 1)

        # Invalid query parameter
        bad_q = self.client.get("/api/readings?status=Unknown")
        self.assertEqual(bad_q.status_code, 400)

        # Summary dashboard counts
        summary = self.client.get("/api/summary").get_json()
        self.assertEqual(summary["total_readings"], 3)
        self.assertEqual(summary["by_status"]["Billed"], 2)
        self.assertEqual(summary["by_status"]["Recorded"], 1)
        self.assertEqual(summary["unique_meters"], 2)
        self.assertEqual(summary["total_units_consumed"], 150.0)


if __name__ == "__main__":
    unittest.main()
