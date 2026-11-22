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

- `app.py` — routes, CSRF, validation, aggregation, exports, Spark job control
- `database.py` — Mongo queries, CRUD, filters, pagination, and metadata
- `templates/base.html` — sidebar shell, top bar, flashes, asset wiring
- `templates/components.html` — reusable Jinja macros
- `static/css/app.css` — centralized design system
- `static/js/` — modular page scripts and shared Chart.js helpers
- `static/vendor/chart.umd.min.js` — local Chart.js bundle
- `spark_graphs.py` — existing batch PNG generation pipeline
- `test_app.py` — deterministic route/data/CRUD checks

## Constraints

- Use the exact design tokens in `static/css/app.css`; do not inline large CSS/JS blocks.
- All values shown in the UI must come from MongoDB or be derived from those records.
- Keep rules: attendance `<25` → Inactive, CGPA `<4.0` → Not Eligible, percentage `CGPA × 9.5`.
- State-changing requests require CSRF. Delete is POST-only with confirmation.
- Do not expose connection strings, credentials, addresses, or unnecessary student contact details.
- Do not use CDN assets; Chart.js is vendored locally.

## Verification

```bash
python -m py_compile app.py database.py spark_graphs.py test_app.py
python test_app.py
```

The test client creates and removes one temporary student record. MongoDB must be running.
