# ⚡ Electricity Consumption Logger

A digital meter reading management system built for the **AI-Assisted Software Engineering Assessment**. It replaces manual paper/spreadsheet tracking with a clean **Streamlit** web interface backed by a **Flask REST API** and **SQLite (`electricity.db`)** database.

> **Architecture Rule:** The Streamlit frontend **never** imports `sqlite3` or touches `electricity.db` directly. Every create, read, update, delete, search, filter, status toggle, and dashboard aggregation is performed through the Flask REST API.

---

## ✨ Features

1. **Add Meter Reading** — Record `Meter No`, `Owner`, `Reading Date`, `Units (kWh)`, and `Status` (`Recorded` / `Billed`). Supports choosing an existing meter (auto-fills owner and displays the previous reading hint) or adding a new meter.
2. **View All Records** — Paginated/scrollable interactive table displaying ID, Meter No, Owner, Reading Date, Previous Units, Current Units, computed Usage (`Δ kWh`), and Status, plus **CSV export**.
3. **Edit & Delete Records** — Full editing with sequence validation and permanent deletion guarded by an explicit confirmation checkbox.
4. **Search & Multi-Field Filtering** — Global search across all key fields plus dedicated filters for `Meter No`, `Owner`, `Status`, `Date From / To`, `Min / Max Units`, and configurable sorting.
5. **Status Tracking (`Recorded` / `Billed`)** — Quick one-click status toggle from the registry table as well as status selection in Add/Edit forms.
6. **Summary Dashboard** — KPI cards (Total Readings, Recorded count & %, Billed count & %, Total Units Consumed, Active Meters), interactive **Altair** charts (Status donut, Monthly Consumption Trend stacked bar, Meter-wise Total Consumption bar), and Meter-wise Overview table.

---

## 🛡️ Business Rule & Validation

### Core Business Rule
> **A new reading cannot be lower than the previous one** for the same meter number (case-insensitive, whitespace-trimmed).

- On **Create (`POST /api/readings`)**: Rejects readings lower than the latest prior reading for the same meter, and also rejects backdated readings higher than a subsequent reading.
- On **Update (`PUT /api/readings/<id>`)**: Ensures the updated value remains ordered between its previous and next readings (`prev.units <= new.units <= next.units`).
- Returns a clear HTTP `400` error identifying the conflicting reading value, date, meter number, and record ID.

### Input Validation (Server-Side Authoritative)
- `meter_no`: Required, 1–30 chars, alphanumeric plus `-`, `_`, `/` (auto-uppercased).
- `owner`: Required, 2–100 chars (extra internal whitespace normalized).
- `reading_date`: Required, valid calendar date in `YYYY-MM-DD` format; future dates rejected.
- `units`: Required, finite non-negative number (`0` to `10,000,000`); booleans, strings, and empty values rejected.
- `status`: Must be exactly `Recorded` or `Billed` (defaults to `Recorded`).
- Query parameters (`date_from`, `date_to`, `min_units`, `max_units`, `status`, `sort_by`, `sort_order`) are strictly validated.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    UI["Streamlit Frontend (frontend/app.py :8501)"] --> Client["HTTP API Client (frontend/api_client.py)"]
    Client -->|"REST / JSON over HTTP"| API["Flask REST API (backend/app.py :5000)"]
    API --> Val["Validation & Sequence Rules (backend/validation.py)"]
    API --> DBModule["Database Layer (backend/database.py)"]
    DBModule --> SQLite[("SQLite Database (electricity.db)")]
```

---

## 📁 Project Structure

```text
Electricity Consumption Logger/
├── .streamlit/config.toml      # Streamlit theme & server configuration
├── backend/
│   ├── __init__.py
│   ├── app.py                  # Flask REST API routes & error handlers
│   ├── database.py             # SQLite connection, schema, delta & neighbor queries
│   └── validation.py           # Field validation & reading sequence rule
├── frontend/
│   ├── __init__.py
│   ├── api_client.py           # Pure HTTP client calling Flask API
│   └── app.py                  # Multi-page Streamlit UI & Altair dashboard
├── tests/
│   ├── __init__.py
│   └── test_api.py             # Automated unittest suite (8 test cases)
├── screenshots/                # Live application screenshots
├── electricity.db              # Pre-seeded SQLite database (24 records, 5 meters)
├── seed_db.py                  # Repeatable seed script (inserts via REST API)
├── run.ps1                     # One-command launcher (Windows PowerShell)
├── requirements.txt            # Python package dependencies
├── PROMPTS.md                  # AI-assisted development prompts, errors & fixes
└── README.md                   # Project documentation
```

---

## 🚀 Setup & Running Locally

### 1. Clone the repository
```bash
git clone https://github.com/Ullas-007/Electricity-Consumption-Logger.git
cd Electricity-Consumption-Logger
```

### 2. Create & activate a virtual environment
**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. (Optional) Re-seed `electricity.db`
A pre-seeded `electricity.db` (24 readings across 5 meters from Aug–Dec 2026) is included. To reset and re-seed fresh sample data via the REST API:
```powershell
python seed_db.py --reset
```

### 4. Start the application

**Option A — One-command launcher (Windows PowerShell):**
```powershell
.\run.ps1
```

**Option B — Two separate terminals (recommended for development):**
- Terminal 1 (Flask REST API on `http://127.0.0.1:5000`):
  ```powershell
  python -m backend.app
  ```
- Terminal 2 (Streamlit UI on `http://127.0.0.1:8501`):
  ```powershell
  streamlit run frontend/app.py
  ```

Open **`http://127.0.0.1:8501`** in your browser.

---

## 🔌 REST API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/health` | Health check and active DB record count |
| `GET` | `/api/readings` | List readings with optional query filters (`q`, `meter_no`, `owner`, `status`, `date_from`, `date_to`, `min_units`, `max_units`, `sort_by`, `sort_order`) |
| `GET` | `/api/readings/<id>` | Get a single meter reading by ID (with computed `previous_units` & `consumption_delta`) |
| `POST` | `/api/readings` | Create a new reading (validates fields & enforces sequence rule) |
| `PUT` | `/api/readings/<id>` | Update an existing reading (full or partial JSON payload) |
| `PATCH` | `/api/readings/<id>/status` | Quickly toggle status between `Recorded` and `Billed` |
| `DELETE` | `/api/readings/<id>` | Permanently delete a reading |
| `GET` | `/api/summary` | Dashboard summary (counts by status, consumption totals, monthly trend, meter breakdown) |
| `GET` | `/api/meters` | Distinct meters with owner and latest reading details |

---

## 🧪 Running Automated Tests

```powershell
python -m unittest discover -s tests -v
```

Tests run against an isolated temporary SQLite database and cover:
- Health check endpoint
- Full CRUD lifecycle (`POST` → `GET` → `PATCH` → `PUT` → `DELETE`) & consumption delta calculation
- Sequence business rule (reject lower reading, allow equal reading, backdated readings, edit bounds, per-meter isolation)
- Mandatory field & invalid value validation (empty/whitespace, invalid calendar date, future date, negative/string/boolean units, bad status, malformed JSON)
- Search, filtering, sorting, invalid query params, and summary aggregations

---

## 📸 Screenshots

| View | Screenshot |
|------|------------|
| **Summary Dashboard** | ![Dashboard](screenshots/01_dashboard.png) |
| **Meter-wise Overview** | ![Meter Overview](screenshots/02_dashboard_overview.png) |
| **Meter Readings Registry & Filters** | ![Meter Readings](screenshots/03_meter_readings.png) |
| **Add Reading (Business Rule Validation)** | ![Add Reading Validation](screenshots/04_add_reading_validation.png) |
| **Edit / Delete Record** | ![Edit / Delete](screenshots/05_edit_delete.png) |

---

## Deliverables Checklist

- [x] Working application (Streamlit UI + Flask REST API)
- [x] SQLite database (`electricity.db`, pre-seeded via API)
- [x] Complete source code (`backend/`, `frontend/`, `seed_db.py`, `tests/`)
- [x] List of prompts, errors & fixes ([PROMPTS.md](PROMPTS.md))
- [x] Application screenshots (`screenshots/`)
- [x] Documentation (`README.md`)
- [x] Virtual environment (`.venv`) & `requirements.txt`
- [x] Git repository with meaningful commit history
