# Goal — load the real student roster from `students data.xlsx`

## What we are trying to achieve

The collection was emptied. We now need to populate it from the only real source we
have — `students data.xlsx` in the project root — so the whole application
(dashboard, analytics, attendance, reports, exports and the Data Explorer) runs on
a full, believable dataset instead of five sample rows.

Only three things in that workbook are real student facts:

1. department
2. student name
3. USN / SRN (used as `student_id`)

Everything else the UI needs is missing from the workbook, so it will be filled
with deterministic **demonstration values**. The distinction between real and
demo fields must be visible in the UI so nobody mistakes the demo numbers for
college records.

## Source and extraction rules

- Read `students data.xlsx` with `openpyxl` in read-only mode; never modify it.
- Ignore the two mixed event lists: **Absentees Sat** and **Long Absentees**.
- Accept a USN cell only when it matches `^[0-9A-Z]{8,}$`.
- Derive the department from the USN prefix, not from the sheet name, then merge
  sheets belonging to the same department:

  | USN prefix | Department |
  |---|---|
  | `SUPMCAGL` | MCA |
  | `SGCS` | CSE |
  | `SGIS` | ISE |
  | `SGEC` | ECE |
  | `SGEE` | EEE |
  | `SGBT` | BioTech |
  | `SGME` | Mechanical |

- Deduplicate by USN. First occurrence wins. Expected result: **655 students**
  (MCA 198, ISE 122, CSE 105, ECE 105, EEE 56, BioTech 60, Mechanical 9).
- MCA intentionally keeps both intake batches (`24SUPMCAGL` and `25SUPMCAGL`)
  because every MCA student in the workbook must be retained.

## Field policy

| Field | Value | Notes |
|---|---|---|
| `student_id` | USN / SRN from the workbook | Real |
| `name` | Student name from the workbook | Real; normalized to uppercase (Phase 2) |
| `department` | Derived from USN prefix | Real |
| `semester` | Strictly **1, 3, 5, 7**; distribution revised in Phase 2 | Demo; no other value may appear |
| `cgpa` | Deterministic demo value on a 0–10 scale | Demo |
| `attendance_percentage` | Deterministic demo value on a 0–100 scale | Demo |
| `status` | Derived from the demo attendance using the app's own 25% rule | Demo but internally consistent |
| `eligible_next_sem` | Derived from the demo CGPA using the app's own 4.0 rule | Demo but internally consistent |
| `enrollment_date` | Deterministic demo date | Demo |
| `email` | Deterministic demo address on `.example` | Demo; masked in the UI by default |
| `phone` | Deterministic demo number | Demo; masked in the UI by default |
| `address` | Deterministic demo campus address | Demo; masked in the UI by default |
| `_id` | `MG01`, `MG02`, … assigned in load order | Explicit string ID, not an ObjectId |

The user wrote `MG665` as the end of the range; there are **655** real students, so
the actual sequence is `MG01` … `MG655`.

## Load order and IDs

The Data Explorer must open with **MCA students first**, then the other
departments. The importer assigns IDs in this order:

1. MCA (198) → `MG01` … `MG198`
2. CSE (105) → `MG199` … `MG303`
3. ISE (122) → `MG304` … `MG425`
4. ECE (105) → `MG426` … `MG530`
5. EEE (56) → `MG531` … `MG586`
6. BioTech (60) → `MG587` … `MG646`
7. Mechanical (9) → `MG647` … `MG655`

Because the IDs are zero-padded inconsistently (`MG9` sorts after `MG100` as a
string), the default table order is computed numerically from the `MG` suffix in
Python rather than by a raw string sort. Clicking any column header still applies
a normal database sort.

The importer is idempotent: it clears the `students` collection and rebuilds it in
one pass so rerunning it cannot create duplicates or shift IDs.

## UI / UX changes

- The Data Explorer defaults to the curated **import order (MCA first)** and says
  so in the card subtitle. Column sorting and all existing filters keep working.
- An informational banner on the Data Explorer states which three fields come
  from the workbook and which nine are demonstration values. It reuses the
  existing `alert alert-info` style — no new design language.
- The semester filter naturally shows only **1, 3, 5, 7** because it is built from
  distinct stored values.
- No new columns are added. The table stays at 13 stored fields + the Record
  action column.
- Dashboard, analytics, attendance, reports and exports need no hard-coded
  changes: they already read from the same collection and will scale to 655 rows.

## Files to change

- `import_students.py` — new, reproducible importer.
- `database.py` — curated-order support in `find_students` via a `record_order`
  sentinel; no change to the stored schema.
- `app.py` — make `record_order` the default Data Explorer sort and expose a
  human-readable order label.
- `templates/data.html` — provenance banner and clearer order label.
- `test_app.py` — add checks for 655 records, MG IDs, MCA-first default order,
  the four-semester rule and the provenance banner.
- `README.md` / `agent.md` — document the importer and demo-value policy.

## Verification

1. `python import_students.py` reports 655 inserted, 0 skipped, and a per-department
   breakdown.
2. Direct Mongo checks: count = 655, `_id` set = `MG01`…`MG655`, distinct semesters
   = `[1, 3, 5, 7]`, first document is MCA.
3. `python -m py_compile app.py database.py import_students.py test_app.py`.
4. `python test_app.py` — full suite passes with the new dataset.
5. Browser check of `/data`: 655 total, MCA on page 1, banner visible, masked
   contacts, working sort/filter/pagination, no console errors.
6. Restart Flask after the import so no stale state is served.

---

# Phase 2 — richer performance analytics and uppercase student names

## What we are trying to achieve now

The roster import works, but the current demonstration values are simple cycles, so
the charts look regular and most students sit in a narrow band. The next pass must

1. show a believable spread of **high, average and low performers**;
2. make department, semester and status charts visibly different from each other;
3. add several non-flat chart types instead of relying on simple bars only; and
4. display **every student name in complete uppercase** wherever names are listed.

The real workbook facts remain limited to **department, student name and
USN/SRN**. All academic/contact fields stay deterministic demonstration values.
The stored schema stays at the same 13 fields, semesters stay limited to
**1, 3, 5, 7**, and IDs stay **MG01 … MG655** in MCA-first import order.

## Name rule

- Clean names while importing: collapse whitespace and call `.upper()` before
  storing, e.g. `RAVI KUMAR`.
- Add a single display helper used by HTML tables, JSON details, CSV and Excel
  exports, and any chart label or tooltip built from a student name. This keeps
  names uppercase even if an older record or a manual edit has mixed case.
- No new name column is added. The `name` field remains the one name field.

## Dynamic demonstration dataset

The importer keeps using a stable seed derived from each real USN, but replaces
the modulo cycles with stratified random generation so the variation is uneven
and realistic while still reproducible on every re-import.

- **Cohorts:** approximately 28% high performers, 50% average performers and
  22% low performers, with department-level weighting so charts differ by
  department.
- **High cohort:** CGPA roughly `8.5–9.9`, attendance roughly `78–98`.
- **Average cohort:** CGPA roughly `5.5–8.4`, attendance roughly `52–82`.
- **Low cohort:** CGPA roughly `1.2–4.6`, attendance roughly `8–48`.
- **Department effects:** small per-department offsets for CGPA and attendance so
  MCA/CSE/ISE/ECE/EEE/BioTech/Mechanical do not all average to the same value.
- **Semester effects:** a mild upward drift for CGPA and attendance from semester
  1 to 7, plus cohort-specific noise, so line charts by semester are not flat.
- **Derived fields:** `status` still follows attendance `<25` → `Inactive`, and
  `eligible_next_sem` still follows CGPA `<4.0` → `Not Eligible`.
- **Outliers:** deterministic top and bottom cases are preserved so “best”,
  “average” and “worst” charts have meaningful extremes.
- All other fields (`enrollment_date`, `email`, `phone`, `address`) remain
  deterministic demo values and keep their current formats.

## Chart and library decisions

Internet research checked the current PyPI releases and the downloadable
`anthropics/knowledge-work-plugins@data-visualization` skill. Skill guidance will
be used for chart selection, accessibility and design principles.

- **Chart.js 4.4.x** — keep for the live Flask pages; it already covers lines,
  grouped/stacked bars, histograms and scatter plots, all bundled locally.
- **Plotly Python 7.x / Plotly.js 4.3.1** — add for interactive violin, box and
  heatmap charts. The current Plotly.js bundle was downloaded from the npm
  registry and vendored into `static/js/`, so pages work without a CDN.
- No pie/donut charts: status, eligibility and cohort composition use stacked
  bars for easier comparison, following the chart-design skill guidance.
- **Seaborn 0.13.x + Matplotlib 3.11.x** — use in `spark_graphs.py` for batch PNG
  statistical charts such as violin plots, box plots and distribution plots.
- **pandas / numpy / scipy** — compute grouped statistics, distributions and
  correlations for all chart payloads.
- No Altair or Bokeh: they would add a second browser runtime without improving
  the required chart set.

`requirements.txt` will list Flask, pandas, numpy, matplotlib, seaborn, plotly,
pymongo, pyspark, openpyxl and apscheduler with current compatible minimum
versions.

## Chart inventory

Dashboard:

- semester trend line (average CGPA and attendance on two axes);
- grouped bar chart for average CGPA by department and semester;
- stacked bars for active/inactive and eligible/not eligible;
- CGPA and attendance histograms;
- horizontal bar charts for top and bottom performers, with uppercase names;
- stacked bars for status and eligibility composition.

Analytics:

- violin plot of CGPA by department;
- violin plot of attendance by department;
- box plot comparing high/average/low cohorts;
- CGPA vs attendance scatter plot coloured by cohort;
- department × semester heatmap for average CGPA;
- multiple bar charts for active/inactive by department and eligibility by
  semester;
- stacked cohort mix bar and semester performance line chart.

Batch/report charts generated by `spark_graphs.py`:

- Seaborn violin and box plots;
- histogram and kernel-density distribution plots;
- department comparison bar charts;
- correlation heatmap and scatter/regression view.

## Implementation sequence

1. Append this plan to `goal.md`.
2. Install/review the selected chart-design skill and pin Python visualization
   dependencies in `requirements.txt`.
3. Update `import_students.py` with normalized uppercase names and stratified
   deterministic demo values.
4. Add a shared uppercase-name helper and use it in serialization, templates,
   exports and chart labels.
5. Add/extend Flask aggregation endpoints for cohort, distribution, heatmap,
   trend and top/bottom payloads.
6. Copy the local Plotly.js bundle to `static/js/` and render the new Plotly
   charts; extend the existing Chart.js files for the remaining charts.
7. Extend `spark_graphs.py` with Seaborn/Matplotlib statistical charts.
8. Update `test_app.py` for uppercase names, cohort spread, semester domain,
   IDs, ordering and new payload/chart routes.
9. Update `README.md` and `agent.md`; re-import MongoDB; restart Flask.

## Verification

1. `python import_students.py` reports 655 inserted, 0 skipped, MG01 … MG655 and
   the expected department counts.
2. Direct Mongo checks: 655 records; every `name` equals `name.upper()`;
   distinct semesters are `[1, 3, 5, 7]`; first record is MCA; no missing or
   duplicate `student_id`.
3. Distribution checks: at least 100 high, 250 average and 100 low performers;
   CGPA range at least `1.2–9.8`; attendance range at least `10–95`; status and
   eligibility counts match their derivation rules.
4. `python -m py_compile app.py database.py import_students.py spark_graphs.py
   test_app.py`.
5. `python test_app.py` passes with the new assertions.
6. Browser check every dashboard and analytics chart, confirm uppercase names in
   tables/tooltips/labels, and confirm zero console errors.
