# AI-Assisted Development Log — Prompts, Errors & Fixes

This document records the prompts used during development of the **Electricity Consumption Logger**, along with AI-generated or implementation issues discovered during review/testing and how they were resolved.

---

## 1. Prompts Used

| # | Phase | Prompt Summary | Output Produced |
|---|-------|----------------|-----------------|
| 1 | Requirements & Architecture | *"Build an Electricity Consumption Logger following the assignment PDF: Python, Streamlit UI, SQLite (`electricity.db`), virtual environment, Git, and a REST API backend (Flask/FastAPI) where all database operations go through the API. Include CRUD, search/filter by any field or status, Recorded/Billed status tracking, summary dashboard, validation, and the rule that a new reading cannot be lower than the previous one."* | Project architecture, `.gitignore`, `requirements.txt`, virtual environment setup, initial Git repo |
| 2 | Database & Validation Layer | *"Design `electricity.db` schema for meter readings (`meter_no`, `owner`, `reading_date`, `units`, `status`, timestamps) with indexes for chronological lookup per meter. Add strict server-side validation rejecting empty mandatory fields, invalid dates, future dates, negative/non-numeric/boolean units, and invalid statuses. Enforce that a reading cannot be lower than the previous reading or higher than a subsequent reading for the same meter."* | `backend/database.py`, `backend/validation.py` |
| 3 | Flask REST API | *"Implement a Flask REST API covering health check, list with search/filter/sort query parameters, single record GET, POST create, PUT update, PATCH status toggle, DELETE record, summary dashboard aggregations (counts by status, monthly trend, meter breakdown), and distinct meters endpoint. Compute consumption delta (Δ kWh) chronologically per meter."* | `backend/app.py` |
| 4 | Streamlit Frontend | *"Build a multi-page Streamlit frontend (`Dashboard`, `Meter Readings`, `Add Reading`, `Edit / Delete`) communicating exclusively over HTTP via a dedicated API client with zero direct SQLite imports. Add KPI cards, Altair charts, CSV export, quick status toggle, existing-meter auto-fill with previous-reading hint, confirmation before delete, and clear error banners."* | `frontend/api_client.py`, `frontend/app.py`, `.streamlit/config.toml`, `run.ps1` |
| 5 | Seed Data & Automated Tests | *"Create a repeatable seed script (`seed_db.py`) that populates 24 realistic meter readings across 5 meters through the Flask REST API. Write an automated `unittest` suite testing CRUD lifecycle, delta calculation, sequence rules (create, equal, backdated, edit, per-meter isolation), input validation, filtering, sorting, and summary stats."* | `seed_db.py`, `electricity.db`, `tests/test_api.py` |
| 6 | Live Browser Verification & UI Polish | *"Launch both the Flask API and Streamlit UI, verify all four pages in the browser, test the business-rule rejection flow live, capture screenshots, and fix any layout or messaging issues discovered."* | `screenshots/*.png`, polished `backend/validation.py` and `frontend/app.py` |
| 7 | Documentation & Deliverables | *"Create a complete `README.md` with setup instructions, architecture diagram, REST API reference, validation & business rules, Git commit workflow, and screenshots; maintain `PROMPTS.md` with real prompts, errors, and fixes."* | `README.md`, `PROMPTS.md` |

---

## 2. Issues / Errors Encountered & Fixes Applied

| # | Area | Issue Encountered | Fix Applied |
|---|------|-------------------|-------------|
| 1 | Environment & Framework Choice | Initial plan considered FastAPI + `pytest`, but the local Python environment already had `Flask 3.1.3`, `streamlit 1.68.0`, `requests`, `pandas`, `altair`, and `pydantic` installed (without `fastapi` or `pytest`). | Used **Flask 3.1.3** (explicitly permitted by the assignment PDF) and Python's built-in `unittest` module with Flask's `test_client()` for zero-friction local execution, while listing dependencies in `requirements.txt`. |
| 2 | Streamlit 1.68 Layout API | Older Streamlit code uses `use_container_width=True`, which is being phased out in newer Streamlit versions. | Verified `width` parameter support on `st.button`, `st.dataframe`, and `st.altair_chart` in Streamlit 1.68.0 and standardized on `width="stretch"`. |
| 3 | UX Feedback on `st.rerun()` | Calling `st.success(...)` immediately before `st.rerun()` on status toggle, edit, and delete actions cleared the confirmation banner before the user could read it. | Introduced `st.session_state["flash_message"]` so success confirmations persist across the rerun and display cleanly at the top of the page. |
| 4 | Duplicate Error Prefix | When a lower reading was rejected, the UI displayed `Business rule violation: Business rule violation: New reading (10,000.00 units)...` because both the API JSON envelope (`"error": "Business rule violation"`) and the detail message inside `backend/validation.py` included the same prefix. | Removed the redundant prefix from `check_reading_sequence_rule()` in `backend/validation.py` so the error reads cleanly once: `Business rule violation: New reading (10,000.00 units) cannot be lower than the previous reading (12,910.00 units)...`. |
| 5 | Meter Readings Filter Truncation | Placing 6 filter controls in a single row inside the `Search & Filter Options` expander caused narrow selectboxes (`Status`, `Sort By`, `Order`) to truncate option text (`Recor`, `Reac`, `N`) when the sidebar was expanded. | Refactored the filter layout into a balanced **3 / 3 / 4** column grid so every input and dropdown label remains legible. |
| 6 | Dashboard Overview Table Clipping | Placing the `Meter-wise Overview` horizontal bar chart and its 7-column summary table side-by-side (`[1.15, 1.35]`) caused the rightmost `Total Usage (kWh)` column to clip horizontally at 1440×900 with the sidebar expanded. | Stacked the bar chart full-width above the summary table so all columns render crisply without clipping. |

---

## 3. Verification Summary

- **Automated API Tests:** `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` → **8 / 8 passed**.
- **Database Seeding:** `seed_db.py --reset` populated `electricity.db` with **24 readings** across **5 meters** strictly via `POST /api/readings`.
- **Live UI Verification:** Confirmed all 4 Streamlit pages render with zero tracebacks or console errors, status filtering updates counts accurately (`24 total` → `8 Recorded`), and submitting `10000` for `MTR-1001` (latest `12,910.00`) is rejected with a clear business rule error message.
