# Agent Notes — SNPSU

## Current implementation

The application is a Flask + MongoDB + PySpark student analytics system with a server-rendered, responsive interface. See `README.md` for the authoritative route list, configuration, analytical rules, and run instructions.

## Run locally

```bash
python -m pip install -r requirements.txt
python app.py
```

Open <http://localhost:4000>. `/` redirects to `/dashboard`.

## Architecture

- `app.py` — routes, admin auth gate, CSRF, validation, aggregation, exports, Spark job control
- `database.py` — Mongo queries, CRUD, filters, whitelisted sorting, curated `record_order`, pagination, and metadata
- `import_students.py` — rebuilds the 655-student collection from `students data.xlsx`
- `goal.md` — workbook import goal plus the dynamic analytics/chart rollout plan
- `templates/base.html` — sidebar shell, top bar, auth user chip, flashes, asset wiring
- `templates/components.html` — reusable Jinja macros
- `templates/login.html` — standalone administrative sign-in screen
- `templates/data.html` — Data Explorer table and record inspector
- `static/css/app.css` — centralized design system and refined UI details
- `static/js/` — modular page scripts, Data Explorer interactions, and shared Chart.js/Plotly helpers
- `static/js/plotly.min.js` — local Plotly.js bundle for violin, box and heatmap charts
- `static/vendor/chart.umd.min.js` — local Chart.js bundle
- `spark_graphs.py` — Seaborn/Matplotlib batch PNG generation with a PySpark path
- `test_app.py` — deterministic route/data/CRUD checks

## Constraints

- Use the exact design tokens in `static/css/app.css`; do not inline large CSS/JS blocks.
- All values shown in the UI must come from MongoDB or be derived from those records.
- Only `student_id`, `name` and `department` are real workbook facts; the other nine fields are deterministic demo values created by `import_students.py`. Keep the provenance banner in `templates/data.html`.
- Every student name must be uppercase in storage, tables, exports, JSON payloads and chart labels. `database.normalize_name` is the shared helper; `import_students.py`, `app.public_student`, form validation and analytics frames all use it.
- Demo performance values are stratified, not cyclic. Preserve high/average/low cohorts and department/semester effects so charts stay varied and non-flat.
- Semesters must stay within `1, 3, 5, 7`. Mongo IDs use the explicit `MG01` … `MG655` scheme. The default Data Explorer order is MCA first, then CSE, ISE, ECE, EEE, BioTech, Mechanical.
- Keep rules: attendance `<25` → Inactive, CGPA `<4.0` → Not Eligible, percentage `CGPA × 9.5`.
- State-changing requests, including login and logout, require CSRF. Delete is POST-only with confirmation.
- All application pages require an authenticated administrator; only `login`, `static`, and 404 handling are public.
- Raw contact values stay masked in the Data Explorer until an admin explicitly reveals them.
- Do not expose connection strings, credentials, addresses, or unnecessary student contact details.
- Do not use CDN assets; Chart.js and Plotly.js are vendored locally.
- Prefer bars, lines, scatter, histograms, box/violin plots and heatmaps over pie/donut charts; use colour-blind-friendly colours and labelled axes.

## Verification

```bash
python -m py_compile app.py database.py import_students.py spark_graphs.py test_app.py
python import_students.py
python test_app.py
```

The test client creates and removes one temporary student record. MongoDB must be running.
