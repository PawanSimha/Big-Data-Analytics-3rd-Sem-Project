# SNPSU — Student Performance Analytics

A Flask + MongoDB + PySpark student performance analytics application with a responsive, server-rendered analytics interface.

## Overview

The application reads and writes the existing `students` MongoDB collection and derives every dashboard, chart, table, and export from those records. It includes:

- Student CRUD with validated forms and confirmation before deletion
- Search and filters for department, semester, status, eligibility, and name/ID
- Dashboard KPIs, charts, department/semester comparisons, and an attention list
- Student profiles with cohort comparisons
- Analytics, attendance, and reports pages backed by real aggregates
- Filtered CSV and Excel exports
- Batch chart generation through the existing Spark/pandas pipeline
- CSRF protection on every state-changing request

## Tech Stack

- Python 3.x
- Flask 3.x and Jinja2
- MongoDB and PyMongo
- Pandas and OpenPyXL
- PySpark 4.x for batch chart generation (pandas fast path also available)
- Chart.js 4.4.4, vendored locally in `static/vendor/`

## Quick Start (Windows)

Double-click **`RUN_SNPSU.bat`** in the project folder. It checks/starts the local MongoDB service, starts the Flask app in its own window, waits until port `4000` is ready, and opens <http://localhost:4000> in your browser. You do not need to start MongoDB or `app.py` manually.

Keep the **SNPSU Flask App** window open while using the application. Close that window (or press `Ctrl+C` in it) to stop the server. Running the launcher again while the app is already up simply reopens the browser.

## Manual start

MongoDB must be running locally on `mongodb://localhost:27017/bigdata` unless you override the environment variables below.

```bash
python -m pip install -r requirements.txt
python app.py
```

Open <http://localhost:4000>.

`/` redirects to `/dashboard`.

## Closing the navigation sidebar

- **Mobile/tablet (≤1024 px):** tap the **X** button at the top-right of the sidebar, tap the dark overlay, press `Esc`, or tap the hamburger button again.
- **Desktop (>1024 px):** the sidebar is intentionally always visible as part of the fixed application shell.

## Pages and Routes

| Route | Purpose |
|---|---|
| `GET /dashboard` | KPIs, charts, comparisons, and students needing attention |
| `GET /students` | Searchable, filterable, paginated student records |
| `GET /students/<student_id>` | Student profile with real cohort comparisons |
| `GET|POST /students/add` | Add a student |
| `GET|POST /students/<student_id>/edit` | Edit a student |
| `POST /students/<student_id>/delete` | Delete a student after confirmation |
| `GET /analytics` | Filtered distribution, comparison, and correlation views |
| `GET /attendance` | Attendance aggregates and students below the threshold |
| `GET /reports` | Filtered report table, charts, and export links |
| `GET /settings` | Project rules, source summary, and data quality counts |
| `GET /spark-charts` | Batch chart gallery, live charts, generation controls, and logs |

Legacy routes `/add-student`, `/edit-student/<id>`, and `/delete-student/<id>` remain available. The legacy delete URL is **POST-only**; a GET request redirects without deleting anything.

## Export Routes

| Route | Purpose |
|---|---|
| `GET /export-csv` | UTF-8 CSV of the current report/student filters |
| `GET /export-excel` | Excel workbook with filtered `Student Data` and `Summary` sheets |

Both exports honour the query string. The Excel `Summary` sheet is built from the same filtered records, not from hard-coded values.

## JSON and Spark Endpoints

| Route | Purpose |
|---|---|
| `GET /api/stats` | Current aggregate counts and averages |
| `GET /spark-charts/data` | Live chart aggregates from MongoDB |
| `GET /spark-charts/status` | Generated file count and latest timestamp |
| `GET /spark-charts/logs` | Recent batch-job log output |
| `POST /spark-charts/generate` | Start a `fast` or `spark` generation job |

JSON POSTs must include the CSRF token in an `X-CSRF-Token` header. Form POSTs include a hidden `_csrf_token` field.

## Analytical Rules

These rules are defined in `app.py` and shown in the Settings page:

- Attendance below **25%** → `Inactive`
- CGPA below **4.0** → `Not Eligible`
- Percentage equivalent → `CGPA × 9.5`
- “Students needing attention” → inactive or not eligible under the rules above

Records with missing or non-numeric CGPA/attendance are handled as zero for aggregates and are counted in the Settings data-quality panel. No synthetic records or invented trends are added.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `MONGO_URI` | `mongodb://localhost:27017/bigdata` | MongoDB connection string |
| `MONGO_DB_NAME` | `bigdata` | Database name |
| `SECRET_KEY` | development fallback | Flask session/CSRF signing key |
| `PORT` | `4000` | HTTP port |
| `FLASK_DEBUG` | `0` | Set to `1` to enable debug mode |
| `SPARK_PACKAGE` | Mongo Spark connector coordinate | Package used by `spark-submit` |
| `USE_SPARK_SUBMIT` | `1` | Set to `0` to run Spark in-process |
| `SPARK_LOG_FILE` | `logs/spark_runs.log` | Batch-job log file |

Set a real `SECRET_KEY` outside local development.

## Tests

```bash
python test_app.py
```

The test suite checks Jinja compilation, all primary routes, data relationships, chart payloads, filters, empty states, filtered CSV/Excel exports, validation, CSRF, CRUD lifecycle, legacy delete behavior, and error pages. It creates and removes one temporary student record.

## Project Structure

- `app.py` — routes, validation, CSRF, aggregates, exports, Spark job control
- `database.py` — MongoDB access, filters, CRUD, metadata, and serialization
- `spark_graphs.py` — unchanged batch chart generation entry point
- `templates/` — base shell, reusable macros, and page templates
- `static/css/app.css` — centralized design system
- `static/js/` — modular page scripts and shared Chart.js helpers
- `static/vendor/chart.umd.min.js` — local Chart.js bundle
- `test_app.py` — deterministic route and data checks

## Limitations

- The project retains its original single-admin model; there is no login/authentication layer.
- The Flask development server is intended for local use. Use a production WSGI server for deployment.
- Full Spark generation needs `spark-submit` and the configured MongoDB Spark connector; the app falls back to an in-process pandas path when unavailable.
- Generated PNGs in `static/images/spark/` are produced by the batch pipeline, not by the live Chart.js views.
