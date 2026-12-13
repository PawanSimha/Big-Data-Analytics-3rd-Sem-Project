# SNPSU — Student Performance Analytics

A Flask + MongoDB + PySpark student performance analytics application with a responsive, server-rendered analytics interface.

## Overview

The application reads and writes the existing `students` MongoDB collection and derives every dashboard, chart, table, and export from those records. It includes:

- Student CRUD with validated forms and confirmation before deletion
- Search and filters for department, semester, status, eligibility, and name/ID
- Dashboard KPIs, line/bar/histogram charts, department/semester comparisons, rankings, and an attention list
- Student profiles with cohort comparisons
- Analytics with Plotly violin, box and heatmap charts plus Chart.js scatter and histogram views
- Attendance and reports pages with fine-grained histograms and stacked multiple bar charts
- Filtered CSV and Excel exports
- Batch chart generation through the existing Spark/pandas pipeline
- Single-admin sign-in with CSRF-protected login/logout and session rotation
- Data Explorer table showing every stored field from MongoDB, with search, filters, sorting, pagination, masked contact fields and per-record JSON inspection
- CSRF protection on every state-changing request

## Tech Stack

- Python 3.x
- Flask 3.x and Jinja2
- MongoDB and PyMongo
- Pandas, NumPy and SciPy for aggregation and distribution work
- Matplotlib 3.11.x and Seaborn 0.13.x for batch statistical PNG charts
- PySpark 4.x for batch chart generation (pandas fast path also available)
- Chart.js 4.4.4 and Plotly.js 4.3.1, both vendored locally; Plotly Python 7.x supports notebook/export work

## Quick Start (Windows)

Double-click **`RUN_SNPSU.bat`** in the project folder. It checks/starts the local MongoDB service, starts the Flask app in its own window, waits until port `4000` is ready, and opens <http://localhost:4000> in your browser. You do not need to start MongoDB or `app.py` manually.

Keep the **SNPSU Flask App** window open while using the application. Close that window (or press `Ctrl+C` in it) to stop the server. Running the launcher again while the app is already up simply reopens the browser.

## Manual start

MongoDB must be running locally on `mongodb://localhost:27017/bigdata` unless you override the environment variables below.

```bash
python -m pip install -r requirements.txt
python app.py
```

Open <http://localhost:4000>. You will be sent to the sign-in page first.

Default local administrator: **pawan.simha** / **pawan.simha**. Override these with `ADMIN_USERNAME` and `ADMIN_PASSWORD` outside local development.

After signing in, `/` redirects to `/dashboard`.

## Closing the navigation sidebar

- **Mobile/tablet (≤1024 px):** tap the **X** button at the top-right of the sidebar, tap the dark overlay, press `Esc`, or tap the hamburger button again.
- **Desktop (>1024 px):** the sidebar is intentionally always visible as part of the fixed application shell.

## Pages and Routes

| Route | Purpose |
|---|---|
| `GET|POST /login` | Administrative sign-in (`GET` renders, `POST` authenticates) |
| `POST /logout` | Ends the administrative session |
| `GET /dashboard` | KPIs, charts, comparisons, and students needing attention |
| `GET /students` | Searchable, filterable, paginated student records |
| `GET /students/<student_id>` | Student profile with real cohort comparisons |
| `GET|POST /students/add` | Add a student |
| `GET|POST /students/<student_id>/edit` | Edit a student |
| `POST /students/<student_id>/delete` | Delete a student after confirmation |
| `GET /analytics` | Filtered distribution, comparison, and correlation views |
| `GET /attendance` | Attendance aggregates and students below the threshold |
| `GET /reports` | Filtered report table, charts, and export links |
| `GET /data` | Raw MongoDB document table with search, filters, sorting and JSON inspection |
| `GET /settings` | Project rules, source summary, and data quality counts |
| `GET /spark-charts` | Batch chart gallery, live charts, generation controls, and logs |

Legacy routes `/add-student`, `/edit-student/<id>`, and `/delete-student/<id>` remain available. The legacy delete URL is **POST-only**; a GET request redirects without deleting anything.

## Export Routes

| Route | Purpose |
|---|---|
| `GET /export-csv` | UTF-8 CSV of the current report/student filters |
| `GET /export-excel` | Excel workbook with filtered `Student Data` and `Summary` sheets |

Both exports honour the query string. The Excel `Summary` sheet is built from the same filtered records, not from hard-coded values.

## Data Explorer

`/data` renders the stored `students` documents in a table with every field, including the Mongo `_id`. It reads directly from MongoDB; no derived or synthetic records are added. By default the table uses the curated **import order (MCA first)**; clicking any column header switches to a normal server-side sort. Search, department/semester/status/eligibility filters, column sorting and page size are applied server-side. Contact fields (email, phone, address) are masked until **Reveal contact fields** is used, and each row has an eye control that shows the complete stored document as formatted JSON.

A banner on the page identifies which fields are real and which are demonstration values.

## Student Dataset

`python import_students.py` rebuilds the `students` collection from `students data.xlsx`. It keeps every MCA student in the workbook (both the `24SUPMCAGL` and `25SUPMCAGL` intakes) and ignores the two mixed event lists (`Absentees Sat`, `Long Absentees`).

| Field | Origin |
|---|---|
| `student_id`, `name`, `department` | Real values from the workbook (department derived from the USN prefix); names are normalized to **uppercase** on import and display |
| `semester`, `cgpa`, `attendance_percentage`, `status`, `eligible_next_sem`, `enrollment_date`, `email`, `phone`, `address` | Deterministic demonstration values |
| `_id` | Explicit `MG01` … `MG655` string IDs in MCA-first load order |

Result: **655 students** — MCA 198, ISE 122, CSE 105, ECE 105, EEE 56, BioTech 60, Mechanical 9. Semesters are restricted to **1, 3, 5 and 7**. Status and eligibility follow the application's own 25% attendance and 4.0 CGPA rules so the dashboards stay internally consistent.

Academic demonstration values are stratified rather than cyclic: seeded cohorts produce roughly 28% high performers, 50% average performers and 22% low performers, with department and semester effects. The current import contains 217 high, 325 average and 113 low students, with CGPA from 1.2 to 9.9 and attendance from 8% to 98%. Every student name is stored and displayed in uppercase. Rerunning the importer replaces the collection rather than appending duplicates.

## Visualizations

Live pages use locally bundled Chart.js and Plotly.js:

- **Dashboard** — semester line/bar trend, stacked status and eligibility bars, department bar, attendance bands, cohort bar and stacked department cohorts, top/bottom ranking bars, and a 20-bin CGPA histogram.
- **Analytics** — CGPA bands, fine histogram, department comparison, cohort mix, attendance/CGPA scatter, eligibility split, semester trend, Plotly violin plots for CGPA and attendance, a cohort box plot, and a department × semester heatmap.
- **Attendance** — attendance bands, department and semester comparisons, and a 20-bin histogram.
- **Reports** — status/eligibility stacked bars, department CGPA, and a stacked cohort-by-department chart.
- **Spark Charts** — batch PNGs include violin plots, box plots, histograms, a heatmap, and grouped/stacked comparisons alongside live Chart.js views.

Chart titles describe the finding, axes are labelled, categorical colours use a colour-blind-friendly palette, and pie/donut charts have been replaced with bars for easier comparison.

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
| `ADMIN_USERNAME` | `pawan.simha` | Administrator username |
| `ADMIN_PASSWORD` | `pawan.simha` | Administrator password (override outside local development) |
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

The test suite checks Jinja compilation, authentication (redirects, invalid credentials, CSRF, sign-out), all primary routes, raw-data table filtering/sorting, the imported dataset (655 records, MG IDs, MCA-first order, four-semester rule, uppercase names, cohort spread and metric ranges), data relationships, chart payloads including Plotly inputs, filters, empty states, filtered CSV/Excel exports, validation, CSRF, CRUD lifecycle, legacy delete behavior, and error pages. It creates and removes one temporary student record.

## Project Structure

- `app.py` — routes, validation, CSRF, aggregates, exports, Spark job control
- `database.py` — MongoDB access, filters, curated ordering, CRUD, metadata, and serialization
- `import_students.py` — rebuilds the collection from `students data.xlsx`
- `goal.md` — workbook import goal plus the dynamic analytics/chart rollout plan
- `spark_graphs.py` — Seaborn/Matplotlib batch chart generation with a PySpark path
- `templates/` — base shell, reusable macros, login, Data Explorer, and chart pages
- `static/css/app.css` — centralized design system
- `static/js/` — modular page scripts, Data Explorer interactions, and shared Chart.js/Plotly helpers
- `static/js/plotly.min.js` — local Plotly.js bundle
- `static/vendor/chart.umd.min.js` — local Chart.js bundle
- `test_app.py` — deterministic route and data checks

## Limitations

- The project uses a single hard-coded administrator account by default; set `ADMIN_USERNAME`, `ADMIN_PASSWORD`, and a real `SECRET_KEY` outside local development. There are no per-user roles.
- Nine of the thirteen stored fields are demonstration values. Do not treat CGPA, attendance, status, eligibility, enrolment dates or contact details as official college records.
- The Flask development server is intended for local use. Use a production WSGI server for deployment.
- Full Spark generation needs `spark-submit` and the configured MongoDB Spark connector; the app falls back to an in-process pandas path when unavailable.
- Generated PNGs in `static/images/spark/` are produced by the batch Seaborn/Matplotlib pipeline, not by the live Chart.js/Plotly.js views.
