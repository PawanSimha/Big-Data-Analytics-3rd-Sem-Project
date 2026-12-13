"""SNPSU — Student Performance Analytics.

Flask application and route layer. Analytics are derived from the existing
MongoDB ``students`` collection; no synthetic records or hard-coded metrics are
used in the interface.
"""

import io
import os
import re
import secrets
import subprocess
import threading
from datetime import datetime
from math import isnan
from time import monotonic

import pandas as pd
from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for
)

from database import (
    COLLECTION_NAME,
    DB_NAME,
    count_students,
    CURATED_SORT,
    delete_student as delete_student_doc,
    find_students,
    get_data_quality,
    get_departments,
    get_semesters,
    get_student,
    get_students_dataframe,
    init_database,
    insert_student,
    normalize_name,
    student_id_exists,
    update_student
)
from spark_graphs import main as run_spark_graphs

# Spark subprocess configuration
SPARK_PACKAGE = os.environ.get(
    'SPARK_PACKAGE',
    'org.mongodb.spark:mongo-spark-connector_2.12:3.0.1'
)
USE_SPARK_SUBMIT = os.environ.get('USE_SPARK_SUBMIT', '1') in ('1', 'true', 'True')
LOG_FILE = os.environ.get('SPARK_LOG_FILE', os.path.join('logs', 'spark_runs.log'))
os.makedirs(os.path.dirname(LOG_FILE) or '.', exist_ok=True)

# Project-defined analytical rules (documented in the UI on Settings).
PASS_CGPA = 4.0
MIN_ATTENDANCE = 25.0
SUPPORTED_SEMESTERS = tuple(range(1, 9))
PER_PAGE = 12

# Single-admin access. Override both values with environment variables outside
# local development; the defaults match the account supplied for this build.
ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'pawan.simha')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'pawan.simha')
AUTH_SESSION_KEY = 'snpsu_authenticated'
LOGIN_ATTEMPTS_KEY = 'snpsu_login_attempts'
LOGIN_WINDOW_KEY = 'snpsu_login_window'
MAX_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 60

# Fields exposed by the Data Explorer, in display order. Contact fields are
# flagged so the table can mask them until the admin explicitly reveals them.
RAW_FIELDS = (
    {'key': 'student_id', 'label': 'Student ID', 'numeric': False, 'sensitive': False},
    {'key': 'name', 'label': 'Name', 'numeric': False, 'sensitive': False},
    {'key': 'department', 'label': 'Department', 'numeric': False, 'sensitive': False},
    {'key': 'semester', 'label': 'Semester', 'numeric': True, 'sensitive': False},
    {'key': 'cgpa', 'label': 'CGPA', 'numeric': True, 'sensitive': False},
    {'key': 'attendance_percentage', 'label': 'Attendance %', 'numeric': True, 'sensitive': False},
    {'key': 'status', 'label': 'Status', 'numeric': False, 'sensitive': False},
    {'key': 'eligible_next_sem', 'label': 'Eligibility', 'numeric': False, 'sensitive': False},
    {'key': 'enrollment_date', 'label': 'Enrolled', 'numeric': False, 'sensitive': False},
    {'key': 'email', 'label': 'Email', 'numeric': False, 'sensitive': True},
    {'key': 'phone', 'label': 'Phone', 'numeric': False, 'sensitive': True},
    {'key': 'address', 'label': 'Address', 'numeric': False, 'sensitive': True},
    {'key': '_id', 'label': 'Mongo ID', 'numeric': False, 'sensitive': False},
)
DATA_SORT_FIELDS = tuple(field['key'] for field in RAW_FIELDS if field['key'] != '_id')
DATA_SORT_OPTIONS = DATA_SORT_FIELDS + (CURATED_SORT,)

app = Flask(__name__)
app.secret_key = os.environ.get(
    'SECRET_KEY',
    'dev-only-snpsu-key-change-me'
)
app.config['JSON_SORT_KEYS'] = False

try:
    init_database()
except Exception:
    # Allow the application to start and surface a clear 500 page if MongoDB is
    # unavailable, rather than crashing at import time.
    app.logger.exception('Database initialization failed; check MongoDB connectivity')


# ---------------------------------------------------------------------------
# Access control: single-admin session gate and CSRF
# ---------------------------------------------------------------------------

PUBLIC_ENDPOINTS = frozenset(('login', 'static'))


def safe_next(target):
    """Return a local path for post-login redirects, or the dashboard."""
    if not target or not isinstance(target, str):
        return url_for('dashboard')
    if target.startswith('/') and not target.startswith('//') and '\\' not in target:
        return target
    return url_for('dashboard')


@app.before_request
def require_login():
    """Redirect unauthenticated requests to the sign-in page.

    Static assets, the login flow and unknown paths (which become 404 pages)
    are deliberately exempt. This hook is registered before CSRF verification
    so unauthenticated POSTs never reveal whether a protected route exists.
    """
    endpoint = request.endpoint
    if endpoint in PUBLIC_ENDPOINTS or endpoint is None:
        return None
    if session.get(AUTH_SESSION_KEY):
        return None

    target = request.full_path.rstrip('?') if request.method in ('GET', 'HEAD') else ''
    return redirect(url_for('login', next=safe_next(target)))


@app.before_request
def prepare_request():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(32)
    g.current_date = datetime.now().strftime('%d %b %Y')


@app.before_request
def verify_csrf():
    if request.method not in ('POST', 'PUT', 'PATCH', 'DELETE'):
        return

    expected = session.get('csrf_token')
    supplied = (
        request.form.get('_csrf_token')
        or request.headers.get('X-CSRF-Token')
        or request.headers.get('X-CSRFToken')
    )
    if not expected or not supplied or not secrets.compare_digest(
        str(expected), str(supplied)
    ):
        app.logger.warning('Rejected %s %s: invalid CSRF token', request.method, request.path)
        abort(400)


@app.context_processor
def inject_common_values():
    username = session.get('username') if session.get(AUTH_SESSION_KEY) else None
    initials = ''.join(part[0] for part in username.split('.') if part)[:2].upper() if username else 'AD'
    return {
        'csrf_token': lambda: session.get('csrf_token', ''),
        'current_date': getattr(g, 'current_date', datetime.now().strftime('%d %b %Y')),
        'admin_username': username,
        'admin_initials': initials or 'AD'
    }


# ---------------------------------------------------------------------------
# Domain helpers
# ---------------------------------------------------------------------------

def calculate_status(attendance):
    if attendance < MIN_ATTENDANCE:
        return 'Inactive'
    return 'Active'


def calculate_eligibility(cgpa):
    if cgpa < PASS_CGPA:
        return 'Not Eligible'
    return 'Eligible'


def cgpa_to_percentage(cgpa):
    return round(float(cgpa) * 9.5, 2)


def safe_float(value, default=0.0):
    try:
        if value is None or (isinstance(value, float) and isnan(value)):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def safe_int(value, default=0):
    try:
        if value is None or value == '':
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def clean_text(value, default=''):
    if value is None:
        return default
    try:
        if pd.isna(value):
            return default
    except (TypeError, ValueError):
        pass
    return str(value).strip()


FRAME_COLUMNS = [
    'student_id', 'name', 'department', 'semester', 'cgpa',
    'attendance_percentage', 'status', 'eligible_next_sem',
    'enrollment_date', 'email', 'phone', 'address'
]


def normalize_frame(docs):
    """Normalize source documents into analytics-ready numeric columns."""
    if not docs:
        empty = pd.DataFrame(columns=FRAME_COLUMNS)
        empty['cgpa_num'] = pd.Series(dtype=float)
        empty['attendance_num'] = pd.Series(dtype=float)
        empty['semester_num'] = pd.Series(dtype=float)
        empty['department_norm'] = pd.Series(dtype=object)
        empty['status_norm'] = pd.Series(dtype=object)
        empty['eligibility_norm'] = pd.Series(dtype=object)
        return empty

    df = pd.DataFrame(docs).copy()
    for column in FRAME_COLUMNS:
        if column not in df.columns:
            df[column] = None

    df['name'] = df['name'].apply(normalize_name)
    df['cgpa_num'] = pd.to_numeric(df['cgpa'], errors='coerce').fillna(0.0).clip(0, 10)
    df['cohort'] = df['cgpa_num'].apply(performance_cohort)
    df['attendance_num'] = (
        pd.to_numeric(df['attendance_percentage'], errors='coerce')
        .fillna(0.0).clip(0, 100)
    )
    df['semester_num'] = pd.to_numeric(df['semester'], errors='coerce').fillna(0)
    df['department_norm'] = df['department'].apply(
        lambda value: clean_text(value, 'Not recorded') or 'Not recorded'
    )
    df['status_norm'] = df.apply(
        lambda row: clean_text(row.get('status'))
        if clean_text(row.get('status')) in ('Active', 'Inactive')
        else calculate_status(row['attendance_num']),
        axis=1
    )
    df['eligibility_norm'] = df.apply(
        lambda row: clean_text(row.get('eligible_next_sem'))
        if clean_text(row.get('eligible_next_sem')) in ('Eligible', 'Not Eligible')
        else calculate_eligibility(row['cgpa_num']),
        axis=1
    )
    return df


def analytics_frame(docs=None):
    if docs is None:
        raw = get_students_dataframe()
        docs = raw.to_dict('records') if not raw.empty else []
    return normalize_frame(docs)


def public_student(doc):
    """Return a display-safe student dict with derived percentage."""
    result = dict(doc)
    result.pop('_id', None)

    cgpa = safe_float(result.get('cgpa'))
    attendance = safe_float(result.get('attendance_percentage'))
    result['cgpa'] = cgpa
    result['attendance_percentage'] = attendance
    result['semester'] = safe_int(result.get('semester'))
    result['percentage'] = cgpa_to_percentage(cgpa)
    result['status'] = clean_text(result.get('status')) or calculate_status(attendance)
    result['eligible_next_sem'] = (
        clean_text(result.get('eligible_next_sem'))
        or calculate_eligibility(cgpa)
    )
    result['department'] = clean_text(result.get('department'), 'Not recorded')
    result['name'] = normalize_name(result.get('name')) or 'UNNAMED STUDENT'
    return result


def build_stats(df):
    total = int(len(df))
    active = int((df['status_norm'] == 'Active').sum()) if total else 0
    inactive = total - active
    eligible = int((df['eligibility_norm'] == 'Eligible').sum()) if total else 0
    not_eligible = total - eligible

    def rate(part):
        return round((part / total) * 100, 1) if total else 0.0

    return {
        'total': total,
        'active': active,
        'inactive': inactive,
        'eligible': eligible,
        'not_eligible': not_eligible,
        'avg_cgpa': round(float(df['cgpa_num'].mean()), 2) if total else 0.0,
        'avg_attendance': round(float(df['attendance_num'].mean()), 1) if total else 0.0,
        'departments': int(df['department_norm'].nunique()) if total else 0,
        'active_rate': rate(active),
        'eligible_rate': rate(eligible),
        'highest_cgpa': round(float(df['cgpa_num'].max()), 2) if total else 0.0,
        'lowest_cgpa': round(float(df['cgpa_num'].min()), 2) if total else 0.0
    }


def department_rows(df):
    rows = []
    for name, group in df.groupby('department_norm', sort=True):
        total = int(len(group))
        rows.append({
            'department': name,
            'students': total,
            'avg_cgpa': round(float(group['cgpa_num'].mean()), 2),
            'avg_attendance': round(float(group['attendance_num'].mean()), 1),
            'eligible': int((group['eligibility_norm'] == 'Eligible').sum()),
            'active': int((group['status_norm'] == 'Active').sum())
        })
    return rows


def semester_rows(df):
    rows = []
    for semester, group in df.groupby('semester_num', sort=True):
        rows.append({
            'semester': int(semester),
            'students': int(len(group)),
            'active': int((group['status_norm'] == 'Active').sum()),
            'eligible': int((group['eligibility_norm'] == 'Eligible').sum()),
            'avg_cgpa': round(float(group['cgpa_num'].mean()), 2),
            'avg_attendance': round(float(group['attendance_num'].mean()), 1)
        })
    return rows


def department_chart_data(df):
    rows = department_rows(df)
    return {
        'labels': [row['department'] for row in rows],
        'cgpa': [row['avg_cgpa'] for row in rows],
        'attendance': [row['avg_attendance'] for row in rows],
        'counts': [row['students'] for row in rows]
    }


def semester_chart_data(df):
    rows = semester_rows(df)
    return {
        'labels': [row['semester'] for row in rows],
        'cgpa': [row['avg_cgpa'] for row in rows],
        'attendance': [row['avg_attendance'] for row in rows]
    }


def status_chart_data(df):
    return {
        'labels': ['Active', 'Inactive'],
        'values': [
            int((df['status_norm'] == 'Active').sum()),
            int((df['status_norm'] == 'Inactive').sum())
        ]
    }


def eligibility_chart_data(df):
    return {
        'labels': ['Eligible', 'Not Eligible'],
        'values': [
            int((df['eligibility_norm'] == 'Eligible').sum()),
            int((df['eligibility_norm'] == 'Not Eligible').sum())
        ]
    }


def cgpa_distribution_data(df):
    cgpa = df['cgpa_num']
    return {
        'labels': ['Below 4.0', '4.0–5.9', '6.0–7.9', '8.0–10.0'],
        'values': [
            int((cgpa < 4).sum()),
            int(((cgpa >= 4) & (cgpa < 6)).sum()),
            int(((cgpa >= 6) & (cgpa < 8)).sum()),
            int((cgpa >= 8).sum())
        ]
    }


def attendance_distribution_data(df):
    attendance = df['attendance_num']
    return {
        'labels': ['Below 25%', '25–49%', '50–74%', '75–100%'],
        'values': [
            int((attendance < 25).sum()),
            int(((attendance >= 25) & (attendance < 50)).sum()),
            int(((attendance >= 50) & (attendance < 75)).sum()),
            int((attendance >= 75).sum())
        ]
    }


def scatter_data(df):
    points = []
    for _, row in df.iterrows():
        points.append({
            'cgpa': round(float(row['cgpa_num']), 2),
            'attendance': round(float(row['attendance_num']), 1),
            'status': row['status_norm'],
            'name': normalize_name(row.get('name')) or 'UNNAMED STUDENT',
            'department': row['department_norm']
        })
    return points


def performance_cohort(cgpa):
    """Derive a display cohort from CGPA without adding a stored field."""
    value = safe_float(cgpa)
    if value < 4.0:
        return 'Low'
    if value < 8.5:
        return 'Average'
    return 'High'


def cohort_chart_data(df):
    values = df['cgpa_num'].apply(performance_cohort)
    return {
        'labels': ['High', 'Average', 'Low'],
        'values': [
            int((values == 'High').sum()),
            int((values == 'Average').sum()),
            int((values == 'Low').sum())
        ]
    }


def department_cohort_data(df):
    rows = []
    for name, group in df.groupby('department_norm', sort=True):
        cohorts = group['cgpa_num'].apply(performance_cohort)
        rows.append({
            'department': name,
            'avg_cgpa': round(float(group['cgpa_num'].mean()), 2),
            'high': int((cohorts == 'High').sum()),
            'average': int((cohorts == 'Average').sum()),
            'low': int((cohorts == 'Low').sum())
        })
    rows.sort(key=lambda row: row['avg_cgpa'], reverse=True)
    return {
        'labels': [row['department'] for row in rows],
        'avg_cgpa': [row['avg_cgpa'] for row in rows],
        'high': [row['high'] for row in rows],
        'average': [row['average'] for row in rows],
        'low': [row['low'] for row in rows]
    }


def histogram_data(df, column, low, high, step):
    """Return evenly spaced frequency bins for a compact histogram."""
    series = df[column]
    edges = []
    cursor = low
    while cursor < high:
        end = min(cursor + step, high)
        edges.append((cursor, end))
        cursor = end

    labels = []
    values = []
    for index, (start, end) in enumerate(edges):
        mask = (series >= start) & (series < end)
        if index == len(edges) - 1:
            mask = mask | (series == end)
        labels.append(f'{start:g}–{end:g}')
        values.append(int(mask.sum()))
    return {'labels': labels, 'values': values}


def ranking_data(df, highest=True, limit=8):
    ranked = df.sort_values(
        ['cgpa_num', 'attendance_num'],
        ascending=[not highest, not highest]
    ).head(limit)
    return [{
        'name': normalize_name(row.get('name')) or 'UNNAMED STUDENT',
        'department': row['department_norm'],
        'cgpa': round(float(row['cgpa_num']), 2)
    } for _, row in ranked.iterrows()]


def plotly_chart_data(df):
    """Supply raw grouped values for interactive violin/box/heatmap charts."""
    departments = sorted(df['department_norm'].unique())
    semesters = sorted(int(value) for value in df['semester_num'].unique())
    cohorts = ['Low', 'Average', 'High']

    def values(metric, column=None, label=None):
        selected = df if column is None else df[df[column] == label]
        return [round(float(value), 2) for value in selected[metric].tolist()]

    heatmap = []
    for department in departments:
        row = []
        for semester in semesters:
            subset = df[
                (df['department_norm'] == department)
                & (df['semester_num'] == semester)
            ]
            row.append(
                round(float(subset['cgpa_num'].mean()), 2)
                if not subset.empty else None
            )
        heatmap.append(row)

    return {
        'departments': departments,
        'semesters': semesters,
        'cohorts': cohorts,
        'cgpa_by_department': [
            values('cgpa_num', 'department_norm', department)
            for department in departments
        ],
        'attendance_by_department': [
            values('attendance_num', 'department_norm', department)
            for department in departments
        ],
        'cgpa_by_cohort': [
            values('cgpa_num', 'cohort', cohort)
            for cohort in cohorts
        ],
        'attendance_by_cohort': [
            values('attendance_num', 'cohort', cohort)
            for cohort in cohorts
        ],
        'heatmap_cgpa': heatmap
    }


def empty_chart_data():
    return {
        'semesters': {'labels': [], 'cgpa': [], 'attendance': []},
        'status': {'labels': ['Active', 'Inactive'], 'values': [0, 0]},
        'eligibility': {'labels': ['Eligible', 'Not Eligible'], 'values': [0, 0]},
        'departments': {'labels': [], 'cgpa': [], 'attendance': [], 'counts': []},
        'attendance_dist': {'labels': [], 'values': []},
        'cgpa_dist': {'labels': [], 'values': []},
        'cohorts': {'labels': ['High', 'Average', 'Low'], 'values': [0, 0, 0]},
        'department_cohorts': {
            'labels': [], 'avg_cgpa': [], 'high': [], 'average': [], 'low': []
        },
        'leaders': [],
        'laggards': [],
        'cgpa_histogram': {'labels': [], 'values': []},
        'attendance_histogram': {'labels': [], 'values': []},
        'plotly': {
            'departments': [], 'semesters': [], 'cohorts': [],
            'cgpa_by_department': [], 'attendance_by_department': [],
            'cgpa_by_cohort': [], 'attendance_by_cohort': [],
            'heatmap_cgpa': []
        },
        'scatter': []
    }


def attention_students(df):
    if df.empty:
        return []
    flagged = df[
        (df['status_norm'] == 'Inactive')
        | (df['eligibility_norm'] == 'Not Eligible')
    ].sort_values(['status_norm', 'eligibility_norm', 'cgpa_num'])
    return [public_student(row.to_dict()) for _, row in flagged.head(8).iterrows()]


def read_filters(keys):
    return {key: clean_text(request.args.get(key, '')) for key in keys}


def filtered_frame(filters):
    return analytics_frame(find_students(
        department=filters.get('department') or None,
        semester=filters.get('semester') or None,
        status=filters.get('status') or None,
        eligibility=filters.get('eligibility') or None
    ))


def analytics_insights(df):
    rows = department_rows(df)
    top = max(rows, key=lambda row: row['avg_cgpa']) if rows else None
    low = min(rows, key=lambda row: row['avg_cgpa']) if rows else None

    correlation = 'Not available'
    if len(df) >= 2 and df['cgpa_num'].nunique() > 1 and df['attendance_num'].nunique() > 1:
        value = df['attendance_num'].corr(df['cgpa_num'])
        if not pd.isna(value):
            correlation = f'{float(value):.2f}'

    return {
        'correlation': correlation,
        'top_department': top['department'] if top else '—',
        'top_cgpa': f"{top['avg_cgpa']:.2f}" if top else '—',
        'low_department': low['department'] if low else '—',
        'low_cgpa': f"{low['avg_cgpa']:.2f}" if low else '—',
        'below_attendance': int((df['attendance_num'] < MIN_ATTENDANCE).sum()),
        'not_eligible': int((df['eligibility_norm'] == 'Not Eligible').sum())
    }


EXPORT_COLUMNS = [
    'student_id', 'name', 'department', 'semester', 'cgpa',
    'percentage', 'attendance_percentage', 'status', 'eligible_next_sem'
]


def export_rows(filters):
    docs = find_students(
        department=filters.get('department') or None,
        semester=filters.get('semester') or None,
        status=filters.get('status') or None,
        eligibility=filters.get('eligibility') or None,
        q=filters.get('q') or None
    )
    rows = [public_student(doc) for doc in docs]
    if not rows:
        return pd.DataFrame(columns=EXPORT_COLUMNS)
    df = pd.DataFrame(rows)
    for column in EXPORT_COLUMNS:
        if column not in df.columns:
            df[column] = ''
    return df[EXPORT_COLUMNS]


def report_link(endpoint, filters):
    return url_for(endpoint, **{key: value for key, value in filters.items() if value})


# ---------------------------------------------------------------------------
# Form validation
# ---------------------------------------------------------------------------

def validate_student_form(form, departments, exclude_id=None):
    errors = {}
    clean = {}

    student_id = clean_text(form.get('student_id'))
    name = normalize_name(form.get('name'))
    email = clean_text(form.get('email'))
    phone = clean_text(form.get('phone'))
    address = clean_text(form.get('address'))
    department = clean_text(form.get('department'))
    semester_raw = clean_text(form.get('semester'))
    cgpa_raw = clean_text(form.get('cgpa'))
    attendance_raw = clean_text(form.get('attendance'))

    if not student_id:
        errors['student_id'] = 'Student ID is required.'
    elif not re.fullmatch(r'[A-Za-z0-9_-]{3,40}', student_id):
        errors['student_id'] = 'Use 3–40 letters, numbers, hyphens or underscores.'
    elif student_id_exists(student_id, exclude=exclude_id):
        errors['student_id'] = 'This student ID already exists.'
    else:
        clean['student_id'] = student_id

    if not name:
        errors['name'] = 'Full name is required.'
    elif len(name) > 100:
        errors['name'] = 'Name must be 100 characters or fewer.'
    else:
        clean['name'] = name

    if email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        errors['email'] = 'Enter a valid email address or leave this blank.'
    else:
        clean['email'] = email

    if phone and not re.fullmatch(r'[0-9+()\-\s]{7,20}', phone):
        errors['phone'] = 'Enter a valid phone number or leave this blank.'
    else:
        clean['phone'] = phone

    if len(address) > 200:
        errors['address'] = 'Address must be 200 characters or fewer.'
    else:
        clean['address'] = address

    if not department:
        errors['department'] = 'Select a department.'
    elif department not in departments:
        errors['department'] = 'Select a department from the list.'
    else:
        clean['department'] = department

    semester = safe_int(semester_raw, default=-1)
    if not semester_raw:
        errors['semester'] = 'Select a semester.'
    elif semester not in SUPPORTED_SEMESTERS:
        errors['semester'] = 'Select a semester from 1 to 8.'
    else:
        clean['semester'] = semester

    try:
        cgpa = round(float(cgpa_raw), 2)
        if not 0 <= cgpa <= 10:
            raise ValueError
        clean['cgpa'] = cgpa
    except (TypeError, ValueError):
        errors['cgpa'] = 'CGPA must be a number between 0 and 10.'

    try:
        attendance = round(float(attendance_raw), 1)
        if not 0 <= attendance <= 100:
            raise ValueError
        clean['attendance_percentage'] = attendance
    except (TypeError, ValueError):
        errors['attendance'] = 'Attendance must be a number between 0 and 100.'

    if 'cgpa' in clean:
        clean['eligible_next_sem'] = calculate_eligibility(clean['cgpa'])
    if 'attendance_percentage' in clean:
        clean['status'] = calculate_status(clean['attendance_percentage'])

    return clean, errors


def render_student_form(title, subtitle, mode, form, errors, action_url):
    return render_template(
        'student_form.html',
        title=title,
        subtitle=subtitle,
        mode=mode,
        form=form,
        errors=errors,
        action_url=action_url,
        departments=get_departments(),
        semesters=list(SUPPORTED_SEMESTERS),
        min_attendance=MIN_ATTENDANCE,
        pass_cgpa=PASS_CGPA
    )


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Sign in the single administrative user."""
    if session.get(AUTH_SESSION_KEY):
        return redirect(safe_next(request.args.get('next')))

    next_path = safe_next(request.args.get('next'))
    error = None

    if request.method == 'POST':
        now = monotonic()
        window_start = session.get(LOGIN_WINDOW_KEY, 0)
        attempts = session.get(LOGIN_ATTEMPTS_KEY, 0)
        if window_start and now - window_start > LOGIN_WINDOW_SECONDS:
            attempts = 0
            window_start = 0

        if attempts >= MAX_LOGIN_ATTEMPTS:
            error = 'Too many sign-in attempts. Please wait a moment and try again.'
        else:
            username = str(request.form.get('username', ''))
            password = str(request.form.get('password', ''))
            valid = (
                secrets.compare_digest(username, ADMIN_USERNAME)
                and secrets.compare_digest(password, ADMIN_PASSWORD)
            )
            if valid:
                # Rotate the session on privilege change to prevent fixation.
                session.clear()
                session['csrf_token'] = secrets.token_hex(32)
                session[AUTH_SESSION_KEY] = True
                session['username'] = ADMIN_USERNAME
                flash('Welcome back. You are signed in.', 'success')
                return redirect(safe_next(request.form.get('next') or next_path))

            session[LOGIN_ATTEMPTS_KEY] = attempts + 1
            session[LOGIN_WINDOW_KEY] = window_start or now
            app.logger.warning('Rejected a sign-in attempt with invalid credentials')
            error = 'The username or password is incorrect.'

    return render_template(
        'login.html',
        error=error,
        next_path=next_path,
        entered_username=request.form.get('username', '')
    )


@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    flash('You have been signed out.', 'info')
    return redirect(url_for('login'))


@app.route('/')
def index():
    return redirect(url_for('dashboard'))


@app.route('/dashboard')
def dashboard():
    df = analytics_frame()
    stats = build_stats(df)
    chart_data = empty_chart_data() if df.empty else {
        **empty_chart_data(),
        'semesters': semester_chart_data(df),
        'status': status_chart_data(df),
        'eligibility': eligibility_chart_data(df),
        'departments': department_chart_data(df),
        'attendance_dist': attendance_distribution_data(df),
        'cohorts': cohort_chart_data(df),
        'department_cohorts': department_cohort_data(df),
        'leaders': ranking_data(df, highest=True),
        'laggards': ranking_data(df, highest=False),
        'cgpa_histogram': histogram_data(df, 'cgpa_num', 0, 10, 0.5),
        'attendance_histogram': histogram_data(
            df, 'attendance_num', 0, 100, 5
        )
    }

    return render_template(
        'dashboard.html',
        stats=stats,
        dept_rows=department_rows(df),
        attention=attention_students(df),
        chart_data=chart_data
    )


@app.route('/students')
def view_students():
    filters = read_filters([
        'q', 'department', 'semester', 'status', 'eligibility'
    ])
    page = max(request.args.get('page', 1, type=int) or 1, 1)
    total = count_students(
        department=filters['department'] or None,
        semester=filters['semester'] or None,
        status=filters['status'] or None,
        eligibility=filters['eligibility'] or None,
        q=filters['q'] or None
    )
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(page, pages)

    docs = find_students(
        department=filters['department'] or None,
        semester=filters['semester'] or None,
        status=filters['status'] or None,
        eligibility=filters['eligibility'] or None,
        q=filters['q'] or None,
        limit=PER_PAGE,
        skip=(page - 1) * PER_PAGE
    )

    return render_template(
        'students.html',
        students=[public_student(doc) for doc in docs],
        departments=get_departments(),
        semesters=get_semesters(),
        filters=filters,
        pagination={
            'page': page,
            'per_page': PER_PAGE,
            'total': total,
            'pages': pages
        }
    )


@app.route('/students/<student_id>')
def student_profile(student_id):
    doc = get_student(student_id)
    if not doc:
        abort(404)

    student = public_student(doc)
    df = analytics_frame()
    stats = build_stats(df)
    dept_df = df[df['department_norm'] == student['department']]

    flags = []
    if student['status'] == 'Inactive':
        flags.append(
            f"Attendance is {student['attendance_percentage']}%, below the "
            f"{MIN_ATTENDANCE:g}% inactivity threshold."
        )
    if student['eligible_next_sem'] == 'Not Eligible':
        flags.append(
            f"CGPA is {student['cgpa']:.2f}, below the {PASS_CGPA:.1f} "
            "eligibility threshold."
        )
    if not flags:
        flags.append('No documented threshold flags are active for this student.')

    cohort = {
        'dept_cgpa': round(float(dept_df['cgpa_num'].mean()), 2) if not dept_df.empty else 0.0,
        'dept_attendance': round(float(dept_df['attendance_num'].mean()), 1) if not dept_df.empty else 0.0,
        'dept_count': int(len(dept_df)),
        'college_cgpa': stats['avg_cgpa'],
        'college_attendance': stats['avg_attendance']
    }
    chart_data = {
        'student': {
            'cgpa': student['cgpa'],
            'attendance': student['attendance_percentage']
        },
        'cohort': cohort
    }

    return render_template(
        'student_profile.html',
        student=student,
        flags=flags,
        cohort=cohort,
        chart_data=chart_data
    )


@app.route('/add-student', methods=['GET', 'POST'])
@app.route('/students/add', methods=['GET', 'POST'])
def add_student():
    departments = get_departments()
    form = {
        key: value for key, value in request.form.items()
        if key != '_csrf_token'
    } if request.method == 'POST' else {}

    if request.method == 'POST':
        clean, errors = validate_student_form(form, departments)
        if errors:
            return render_student_form(
                'Add student',
                'Create a new student record using the fields below.',
                'add', form, errors, url_for('add_student')
            )

        document = dict(clean)
        document['enrollment_date'] = datetime.now().strftime('%Y-%m-%d')
        try:
            insert_student(document)
        except ValueError as exc:
            errors['student_id'] = str(exc)
            return render_student_form(
                'Add student',
                'Create a new student record using the fields below.',
                'add', form, errors, url_for('add_student')
            )
        except Exception:
            app.logger.exception('Failed to add student')
            flash('The student could not be saved. Please try again.', 'danger')
            return render_student_form(
                'Add student',
                'Create a new student record using the fields below.',
                'add', form, {'_form': 'Database error. No changes were saved.'},
                url_for('add_student')
            )

        flash('Student added successfully.', 'success')
        return redirect(url_for('student_profile', student_id=document['student_id']))

    return render_student_form(
        'Add student',
        'Create a new student record using the fields below.',
        'add', form, {}, url_for('add_student')
    )


@app.route('/edit-student/<student_id>', methods=['GET', 'POST'])
@app.route('/students/<student_id>/edit', methods=['GET', 'POST'])
def edit_student(student_id):
    doc = get_student(student_id)
    if not doc:
        abort(404)

    departments = get_departments()
    if request.method == 'POST':
        form = {
            key: value for key, value in request.form.items()
            if key != '_csrf_token'
        }
        form['student_id'] = student_id
        clean, errors = validate_student_form(
            form, departments, exclude_id=student_id
        )
        if errors:
            return render_student_form(
                'Edit student',
                f"Update academic details for {public_student(doc)['name']}.",
                'edit', form, errors,
                url_for('edit_student', student_id=student_id)
            )

        try:
            updated = update_student(student_id, clean)
        except Exception:
            app.logger.exception('Failed to update student %s', student_id)
            flash('The student could not be updated. Please try again.', 'danger')
            updated = False

        if not updated:
            flash('The student record was not found. No changes were saved.', 'warning')
            return redirect(url_for('view_students'))

        flash('Student updated successfully.', 'success')
        return redirect(url_for('student_profile', student_id=student_id))

    return render_student_form(
        'Edit student',
        f"Update academic details for {public_student(doc)['name']}.",
        'edit', public_student(doc), {},
        url_for('edit_student', student_id=student_id)
    )


def perform_delete(student_id):
    try:
        deleted = delete_student_doc(student_id)
        if deleted:
            flash('Student deleted successfully.', 'success')
        else:
            flash('Student not found. No changes were made.', 'warning')
    except Exception:
        app.logger.exception('Failed to delete student %s', student_id)
        flash('The student could not be deleted. Please try again.', 'danger')
    return redirect(url_for('view_students'))


@app.route('/students/<student_id>/delete', methods=['POST'])
def delete_student_route(student_id):
    return perform_delete(student_id)


@app.route('/delete-student/<student_id>', methods=['GET', 'POST'])
def legacy_delete_student(student_id):
    """Keep the old URL working without allowing destructive GET requests."""
    if request.method == 'POST':
        return perform_delete(student_id)
    flash('Deletion must be confirmed from the student list.', 'warning')
    return redirect(url_for('view_students'))


@app.route('/analytics')
def analytics():
    filters = read_filters(['department', 'semester'])
    df = filtered_frame(filters)
    stats = build_stats(df)
    rows = semester_rows(df)
    chart_data = empty_chart_data() if df.empty else {
        **empty_chart_data(),
        'cgpa_dist': cgpa_distribution_data(df),
        'departments': department_chart_data(df),
        'scatter': scatter_data(df),
        'eligibility': eligibility_chart_data(df),
        'semesters': semester_chart_data(df),
        'cohorts': cohort_chart_data(df),
        'cgpa_histogram': histogram_data(df, 'cgpa_num', 0, 10, 0.5),
        'attendance_histogram': histogram_data(df, 'attendance_num', 0, 100, 5),
        'plotly': plotly_chart_data(df)
    }

    return render_template(
        'analytics.html',
        filters=filters,
        departments=get_departments(),
        semesters=get_semesters(),
        has_data=not df.empty,
        stats=stats,
        sem_rows=rows,
        insights=analytics_insights(df),
        chart_data=chart_data
    )


@app.route('/attendance')
def attendance():
    df = analytics_frame()
    stats = build_stats(df)
    distribution = attendance_distribution_data(df)
    low_df = df[df['attendance_num'] < MIN_ATTENDANCE].sort_values('attendance_num')
    low_students = [public_student(row.to_dict()) for _, row in low_df.iterrows()]

    chart_data = empty_chart_data() if df.empty else {
        **empty_chart_data(),
        'distribution': distribution,
        'departments': department_chart_data(df),
        'semesters': semester_chart_data(df),
        'attendance_histogram': histogram_data(df, 'attendance_num', 0, 100, 5)
    }

    return render_template(
        'attendance.html',
        stats={
            'total': stats['total'],
            'avg': stats['avg_attendance'],
            'above_75': distribution['values'][3],
            'mid': distribution['values'][1] + distribution['values'][2],
            'below_25': distribution['values'][0]
        },
        low_students=low_students,
        chart_data=chart_data
    )


@app.route('/reports')
def reports():
    filters = read_filters([
        'department', 'semester', 'status', 'eligibility'
    ])
    df = filtered_frame(filters)
    stats = build_stats(df)
    chart_data = empty_chart_data() if df.empty else {
        **empty_chart_data(),
        'status': status_chart_data(df),
        'eligibility': eligibility_chart_data(df),
        'departments': department_chart_data(df),
        'department_cohorts': department_cohort_data(df)
    }

    return render_template(
        'reports.html',
        filters=filters,
        departments=get_departments(),
        semesters=get_semesters(),
        has_data=not df.empty,
        stats=stats,
        rows=[public_student(doc) for doc in find_students(
            department=filters['department'] or None,
            semester=filters['semester'] or None,
            status=filters['status'] or None,
            eligibility=filters['eligibility'] or None
        )],
        dept_rows=department_rows(df),
        chart_data=chart_data,
        csv_url=report_link('export_csv', filters),
        excel_url=report_link('export_excel', filters)
    )


@app.route('/settings')
def settings():
    stats = build_stats(analytics_frame())
    return render_template(
        'settings.html',
        min_attendance=MIN_ATTENDANCE,
        pass_cgpa=PASS_CGPA,
        system_info={
            'database': DB_NAME,
            'collection': COLLECTION_NAME,
            'students': stats['total'],
            'departments': stats['departments'],
            'version': '1.0'
        },
        data_quality=get_data_quality()
    )


# ---------------------------------------------------------------------------
# Data Explorer
# ---------------------------------------------------------------------------

@app.route('/data')
def data_explorer():
    """Show the stored student documents as a filterable, sortable table."""
    filters = read_filters([
        'q', 'department', 'semester', 'status', 'eligibility'
    ])
    per_page = request.args.get('per_page', PER_PAGE, type=int) or PER_PAGE
    per_page = min(max(per_page, 6), 100)

    sort_field = request.args.get('sort', CURATED_SORT)
    if sort_field not in DATA_SORT_OPTIONS:
        sort_field = CURATED_SORT
    sort_dir = request.args.get('dir', 'asc')
    if sort_dir not in ('asc', 'desc'):
        sort_dir = 'asc'
    order_label = (
        'import order (MCA first)'
        if sort_field == CURATED_SORT
        else f'{sort_field} {sort_dir}'
    )

    total = count_students(
        department=filters['department'] or None,
        semester=filters['semester'] or None,
        status=filters['status'] or None,
        eligibility=filters['eligibility'] or None,
        q=filters['q'] or None
    )
    pages = max(1, (total + per_page - 1) // per_page)
    page = min(max(request.args.get('page', 1, type=int) or 1, 1), pages)

    docs = find_students(
        department=filters['department'] or None,
        semester=filters['semester'] or None,
        status=filters['status'] or None,
        eligibility=filters['eligibility'] or None,
        q=filters['q'] or None,
        limit=per_page,
        skip=(page - 1) * per_page,
        sort_field=sort_field,
        sort_dir=sort_dir
    )

    return render_template(
        'data.html',
        students=docs,
        fields=RAW_FIELDS,
        filters=filters,
        sort_field=sort_field,
        sort_dir=sort_dir,
        order_label=order_label,
        departments=get_departments(),
        semesters=get_semesters(),
        pagination={
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': pages
        },
        collection_name=COLLECTION_NAME,
        database_name=DB_NAME
    )


# ---------------------------------------------------------------------------
# Exports and APIs
# ---------------------------------------------------------------------------

@app.route('/export-csv')
def export_csv():
    filters = read_filters([
        'q', 'department', 'semester', 'status', 'eligibility'
    ])
    df = export_rows(filters)
    if df.empty:
        flash('No records match the current report filters.', 'warning')
        return redirect(report_link('reports', filters))

    output = io.BytesIO()
    output.write(df.to_csv(index=False).encode('utf-8-sig'))
    output.seek(0)
    filename = f"college_report_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return send_file(
        output,
        mimetype='text/csv; charset=utf-8',
        as_attachment=True,
        download_name=filename
    )


@app.route('/export-excel')
def export_excel():
    filters = read_filters([
        'q', 'department', 'semester', 'status', 'eligibility'
    ])
    df = export_rows(filters)
    if df.empty:
        flash('No records match the current report filters.', 'warning')
        return redirect(report_link('reports', filters))

    stats = build_stats(filtered_frame(filters))
    summary = pd.DataFrame([
        {'Metric': 'Total students', 'Value': stats['total']},
        {'Metric': 'Active students', 'Value': stats['active']},
        {'Metric': 'Inactive students', 'Value': stats['inactive']},
        {'Metric': 'Eligible students', 'Value': stats['eligible']},
        {'Metric': 'Not eligible students', 'Value': stats['not_eligible']},
        {'Metric': 'Average CGPA', 'Value': stats['avg_cgpa']},
        {'Metric': 'Average attendance %', 'Value': stats['avg_attendance']},
        {'Metric': 'Eligibility rate %', 'Value': stats['eligible_rate']}
    ])

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Student Data', index=False)
        summary.to_excel(writer, sheet_name='Summary', index=False)
    output.seek(0)

    filename = f"college_report_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )


@app.route('/api/stats')
def get_stats():
    stats = build_stats(analytics_frame())
    return jsonify({
        'total_students': stats['total'],
        'active_students': stats['active'],
        'inactive_students': stats['inactive'],
        'eligible_students': stats['eligible'],
        'not_eligible_students': stats['not_eligible'],
        'avg_cgpa': stats['avg_cgpa'],
        'avg_attendance': stats['avg_attendance'],
        'departments': stats['departments']
    })


# ---------------------------------------------------------------------------
# Spark batch chart generation (existing functionality, refreshed UI)
# ---------------------------------------------------------------------------

def spark_image_dir():
    return os.path.join(app.static_folder, 'images', 'spark')


def append_spark_log(text):
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as handle:
            handle.write(text + '\n')
    except Exception:
        app.logger.exception('Failed writing to spark log file')


@app.route('/spark-charts')
def spark_charts():
    img_dir = spark_image_dir()
    images = []
    if os.path.exists(img_dir):
        for fname in sorted(
            os.listdir(img_dir),
            key=lambda name: os.path.getmtime(os.path.join(img_dir, name)),
            reverse=True
        ):
            if fname.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
                images.append({
                    'name': fname,
                    'url': f"{app.static_url_path}/images/spark/{fname}"
                })
    return render_template('spark_charts.html', images=images)


@app.route('/spark-charts/generate', methods=['POST'])
def spark_charts_generate():
    img_dir = spark_image_dir()
    os.makedirs(img_dir, exist_ok=True)

    data = request.get_json(silent=True) or {}
    mode = data.get('mode') if isinstance(data, dict) else None
    mode = mode or request.form.get('mode') or 'fast'
    mode = 'spark' if str(mode).lower() in ('spark', 'full') else 'fast'

    def job():
        header = (
            f"=== Spark job started at {datetime.now().isoformat()} "
            f"(mode={mode}, use_spark_submit={USE_SPARK_SUBMIT}) ==="
        )
        append_spark_log(header)

        if mode == 'fast':
            append_spark_log('Running FAST generation (pandas + pymongo)')
            try:
                run_spark_graphs(outdir=img_dir, use_fast=True)
                append_spark_log('Fast generation succeeded')
            except Exception as exc:
                append_spark_log(f'Fast generation failed: {exc}')
                app.logger.exception('Error in fast generation: %s', exc)
            append_spark_log(f"=== Spark job finished at {datetime.now().isoformat()} ===")
            return

        if USE_SPARK_SUBMIT:
            cmd = [
                'spark-submit',
                '--packages', SPARK_PACKAGE,
                os.path.join(os.getcwd(), 'spark_graphs.py'),
                '--outdir', img_dir
            ]
            append_spark_log("Running command: " + ' '.join(cmd))
            try:
                proc = subprocess.run(
                    cmd, capture_output=True, text=True, timeout=3600
                )
                append_spark_log('--- STDOUT ---')
                append_spark_log(proc.stdout)
                append_spark_log('--- STDERR ---')
                append_spark_log(proc.stderr)
                append_spark_log(f'Exit code: {proc.returncode}')
                if proc.returncode != 0:
                    append_spark_log('spark-submit failed, falling back to in-process run')
                    run_spark_graphs(outdir=img_dir)
                    append_spark_log('In-process run succeeded')
            except FileNotFoundError:
                append_spark_log('spark-submit not found on PATH; running in-process')
                try:
                    run_spark_graphs(outdir=img_dir)
                    append_spark_log('In-process run succeeded')
                except Exception as exc:
                    append_spark_log(f'In-process run failed: {exc}')
                    app.logger.exception('Error generating spark charts: %s', exc)
            except Exception as exc:
                append_spark_log(f'Exception when running spark-submit: {exc}')
                app.logger.exception('Exception when running spark-submit: %s', exc)
        else:
            try:
                run_spark_graphs(outdir=img_dir)
                append_spark_log('In-process run succeeded')
            except Exception as exc:
                append_spark_log(f'In-process run failed: {exc}')
                app.logger.exception('Error generating spark charts: %s', exc)

        append_spark_log(f"=== Spark job finished at {datetime.now().isoformat()} ===")

    threading.Thread(target=job, daemon=True).start()
    return jsonify({'started': True, 'mode': mode}), 202


@app.route('/spark-charts/status')
def spark_charts_status():
    img_dir = spark_image_dir()
    result = {'count': 0, 'latest': None}
    if os.path.exists(img_dir):
        files = [
            name for name in os.listdir(img_dir)
            if name.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))
        ]
        result['count'] = len(files)
        if files:
            latest = max(
                files, key=lambda name: os.path.getmtime(os.path.join(img_dir, name))
            )
            result['latest'] = int(
                os.path.getmtime(os.path.join(img_dir, latest))
            )
    return jsonify(result)


@app.route('/spark-charts/logs')
def spark_charts_logs():
    limit = max(1, min(request.args.get('n', 200, type=int) or 200, 500))
    try:
        if not os.path.exists(LOG_FILE):
            return jsonify({'logs': ''})
        with open(LOG_FILE, 'r', encoding='utf-8') as handle:
            lines = handle.readlines()
        return jsonify({'logs': ''.join(lines[-limit:])})
    except Exception as exc:
        app.logger.exception('Error reading spark logs: %s', exc)
        return jsonify({'logs': f'Error reading logs: {exc}'})


@app.route('/spark-charts/data')
def spark_charts_data():
    try:
        df = analytics_frame()
        if df.empty:
            return jsonify({'ok': False, 'message': 'no data', 'data': {}})

        department = department_chart_data(df)
        status = status_chart_data(df)
        eligibility = eligibility_chart_data(df)
        semester = semester_chart_data(df)

        data = {
            'departments': {
                'labels': department['labels'],
                'avg_cgpa': department['cgpa'],
                'counts': department['counts']
            },
            'status': {
                'labels': status['labels'],
                'counts': status['values']
            },
            'eligibility': {
                'labels': eligibility['labels'],
                'counts': eligibility['values']
            },
            'semester': {
                'semesters': semester['labels'],
                'avg_cgpa': semester['cgpa'],
                'avg_attendance': semester['attendance']
            },
            'cohorts': cohort_chart_data(df),
            'department_cohorts': department_cohort_data(df),
            'cgpa_histogram': histogram_data(df, 'cgpa_num', 0, 10, 0.5),
            'scatter': scatter_data(df)
        }
        return jsonify({'ok': True, 'data': data})
    except Exception as exc:
        app.logger.exception('Error preparing spark chart data: %s', exc)
        return jsonify({'ok': False, 'message': str(exc), 'data': {}})


# ---------------------------------------------------------------------------
# User-friendly error pages
# ---------------------------------------------------------------------------

@app.errorhandler(400)
def bad_request(error):
    return render_template(
        'error.html',
        code=400,
        title='Invalid request',
        message='The request could not be accepted. Refresh the page and try again.'
    ), 400


@app.errorhandler(404)
def not_found(error):
    return render_template(
        'error.html',
        code=404,
        title='Page not found',
        message='The page or student record you requested does not exist.'
    ), 404


@app.errorhandler(500)
def internal_error(error):
    app.logger.exception('Unhandled server error: %s', error)
    return render_template(
        'error.html',
        code=500,
        title='Something went wrong',
        message='Please try again. If the problem continues, contact the administrator.'
    ), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', '4000'))
    debug = os.environ.get('FLASK_DEBUG', '0') in ('1', 'true', 'True')
    print(f'SNPSU running at http://localhost:{port}')
    app.run(debug=debug, host='0.0.0.0', port=port)
