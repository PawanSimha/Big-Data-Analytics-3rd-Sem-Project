"""Rebuild the ``students`` collection from ``students data.xlsx``.

Only three facts in the workbook are real: department (derived from the USN
prefix), student name, and the USN/SRN itself. The remaining fields are filled
with deterministic demonstration values so the analytics UI has a complete,
internally consistent dataset to render.

The demonstration values are deliberately uneven: each student is assigned to
a high, average or low performance cohort with department and semester effects.
This gives the charts visible differences instead of regular modulo patterns.
Names are normalized to uppercase before they are stored.

The script is idempotent: it replaces the collection contents in one pass.
"""

import hashlib
import random
import re
from collections import OrderedDict

from openpyxl import load_workbook

from database import get_collection, normalize_name

WORKBOOK = 'students data.xlsx'
SKIP_SHEETS = frozenset(('Absentees Sat', 'Long Absentees'))
USN_PATTERN = re.compile(r'^[0-9A-Z]{8,}$')

# Department order is also the Mongo ID order: MCA first, then the others.
DEPARTMENTS = (
    ('SUPMCAGL', 'MCA'),
    ('SGCS', 'CSE'),
    ('SGIS', 'ISE'),
    ('SGEC', 'ECE'),
    ('SGEE', 'EEE'),
    ('SGBT', 'BioTech'),
    ('SGME', 'Mechanical'),
)
SEMESTERS = (1, 3, 5, 7)

# Small, fixed effects keep departments and semesters visibly different while
# remaining reproducible across re-imports.
DEPARTMENT_PROFILES = {
    'MCA': {'cgpa': 0.26, 'attendance': 2.2, 'high': 0.34, 'low': 0.18},
    'CSE': {'cgpa': 0.18, 'attendance': 1.5, 'high': 0.32, 'low': 0.20},
    'ISE': {'cgpa': 0.06, 'attendance': 0.4, 'high': 0.28, 'low': 0.22},
    'ECE': {'cgpa': -0.04, 'attendance': -0.3, 'high': 0.26, 'low': 0.24},
    'EEE': {'cgpa': -0.18, 'attendance': -1.4, 'high': 0.22, 'low': 0.28},
    'BioTech': {'cgpa': -0.11, 'attendance': -0.8, 'high': 0.24, 'low': 0.27},
    'Mechanical': {'cgpa': 0.12, 'attendance': 1.0, 'high': 0.30, 'low': 0.21},
}

SEMESTER_WEIGHTS = {
    'MCA': (0.18, 0.22, 0.28, 0.32),
    'CSE': (0.22, 0.27, 0.28, 0.23),
    'ISE': (0.25, 0.25, 0.26, 0.24),
    'ECE': (0.27, 0.26, 0.25, 0.22),
    'EEE': (0.30, 0.26, 0.24, 0.20),
    'BioTech': (0.28, 0.27, 0.25, 0.20),
    'Mechanical': (0.22, 0.25, 0.28, 0.25),
}

# (mean, standard deviation, minimum, maximum)
COHORT_METRICS = {
    'high': {
        'cgpa': (9.05, 0.55, 8.50, 9.90),
        'attendance': (88.0, 6.2, 75.0, 98.0),
    },
    'average': {
        'cgpa': (6.75, 1.15, 4.60, 8.50),
        'attendance': (66.0, 10.0, 45.0, 86.0),
    },
    'low': {
        'cgpa': (2.85, 0.90, 1.20, 4.50),
        'attendance': (27.0, 10.5, 8.0, 52.0),
    },
}


def department_for(usn):
    """Map a USN prefix to a department, or None when it is not one of ours."""
    code = re.sub(r'[0-9]', '', usn).upper()
    for prefix, department in DEPARTMENTS:
        if prefix in code:
            return department
    return None


def read_roster(path=WORKBOOK):
    """Return an insertion-ordered mapping of USN -> (department, name)."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    roster = OrderedDict()
    try:
        for sheet in workbook.worksheets:
            if sheet.title in SKIP_SHEETS:
                continue
            for row in sheet.iter_rows(values_only=True):
                if len(row) < 3 or not isinstance(row[2], str):
                    continue
                usn = row[2].strip()
                if not USN_PATTERN.match(usn):
                    continue
                department = department_for(usn)
                if not department or usn in roster:
                    continue
                name = normalize_name(row[1])
                roster[usn] = (department, name)
    finally:
        workbook.close()
    return roster


def seeded_random(usn):
    """Create a stable RNG from the real USN so re-imports do not reshuffle."""
    seed = int.from_bytes(hashlib.sha256(usn.encode('utf-8')).digest()[:8], 'big')
    return random.Random(seed)


def clamp(value, low, high):
    return max(low, min(high, value))


def sampled_metric(rng, spec, shift=0.0):
    """Sample one metric from a cohort distribution and keep it in range."""
    mean, deviation, low, high = spec
    return round(clamp(rng.gauss(mean + shift, deviation), low, high), 1)


def choose_semester(rng, department):
    weights = SEMESTER_WEIGHTS[department]
    return rng.choices(SEMESTERS, weights=weights, k=1)[0]


def choose_cohort(rng, department):
    profile = DEPARTMENT_PROFILES[department]
    roll = rng.random()
    if roll < profile['high']:
        return 'high'
    if roll < 1 - profile['low']:
        return 'average'
    return 'low'


def demo_values(index, usn, department):
    """Build deterministic, stratified demonstration values for one record."""
    rng = seeded_random(usn)
    profile = DEPARTMENT_PROFILES[department]
    semester = choose_semester(rng, department)
    cohort = choose_cohort(rng, department)
    stage = (semester - 1) // 2

    metrics = COHORT_METRICS[cohort]
    cgpa = sampled_metric(
        rng, metrics['cgpa'], profile['cgpa'] + 0.12 * stage
    )
    attendance = sampled_metric(
        rng, metrics['attendance'], profile['attendance'] + 1.4 * stage
    )

    year = 2026 - stage
    month = rng.randint(1, 12)
    day = rng.randint(1, 28)

    return {
        'semester': semester,
        'cgpa': cgpa,
        'attendance_percentage': attendance,
        'status': 'Inactive' if attendance < 25 else 'Active',
        'eligible_next_sem': 'Not Eligible' if cgpa < 4.0 else 'Eligible',
        'enrollment_date': f'{year:04d}-{month:02d}-{day:02d}',
        'email': f'student{index + 1:03d}@college.example',
        'phone': f'9{rng.randint(100000000, 999999999)}',
        'address': f'Hostel {rng.choice("ABCD")} Block, SNPSU Campus',
    }


def refresh_derived_fields(document):
    """Keep status and eligibility consistent after any metric adjustment."""
    document['status'] = (
        'Inactive' if document['attendance_percentage'] < 25 else 'Active'
    )
    document['eligible_next_sem'] = (
        'Not Eligible' if document['cgpa'] < 4.0 else 'Eligible'
    )


def apply_extremes(documents):
    """Guarantee clear top and bottom cases for ranking charts."""
    ordered = sorted(documents, key=lambda doc: (doc['cgpa'], doc['student_id']))
    for rank, document in enumerate(ordered[:8]):
        document['cgpa'] = round(1.20 + rank * 0.15, 1)
        document['attendance_percentage'] = round(8.0 + rank * 1.6, 1)
        refresh_derived_fields(document)

    for rank, document in enumerate(reversed(ordered[-8:])):
        document['cgpa'] = round(9.90 - rank * 0.10, 1)
        document['attendance_percentage'] = round(98.0 - rank * 0.9, 1)
        refresh_derived_fields(document)


def build_documents(roster):
    """Group by department and assign sequential MG IDs, MCA first."""
    grouped = OrderedDict((name, []) for _, name in DEPARTMENTS)
    for usn, (department, name) in roster.items():
        grouped[department].append((usn, name))

    documents = []
    for department, students in grouped.items():
        for usn, name in students:
            index = len(documents)
            documents.append({
                '_id': f'MG{index + 1:02d}',
                'student_id': usn,
                'name': name,
                'department': department,
                **demo_values(index, usn, department)
            })

    apply_extremes(documents)
    return documents


def performance_summary(documents):
    """Return compact spread statistics for the import report."""
    cgpas = [doc['cgpa'] for doc in documents]
    attendance = [doc['attendance_percentage'] for doc in documents]
    return {
        'high': sum(1 for value in cgpas if value >= 8.5),
        'average': sum(1 for value in cgpas if 4.0 <= value < 8.5),
        'low': sum(1 for value in cgpas if value < 4.0),
        'active': sum(1 for doc in documents if doc['status'] == 'Active'),
        'eligible': sum(
            1 for doc in documents if doc['eligible_next_sem'] == 'Eligible'
        ),
        'cgpa_range': (min(cgpas), max(cgpas)),
        'attendance_range': (min(attendance), max(attendance)),
    }


def main():
    roster = read_roster()
    documents = build_documents(roster)
    collection = get_collection()
    collection.delete_many({})
    if documents:
        collection.insert_many(documents)

    counts = {}
    for document in documents:
        counts[document['department']] = counts.get(document['department'], 0) + 1

    summary = performance_summary(documents)
    print(f'Loaded {len(documents)} students into {collection.name}.')
    for department in counts:
        print(f'  {department:12} {counts[department]:3}')
    if documents:
        print(f'IDs: {documents[0]["_id"]} … {documents[-1]["_id"]}')
        print(
            'Performance: '
            f'high={summary["high"]}, average={summary["average"]}, '
            f'low={summary["low"]}'
        )
        print(
            f'CGPA {summary["cgpa_range"][0]}–{summary["cgpa_range"][1]}, '
            f'attendance {summary["attendance_range"][0]}–'
            f'{summary["attendance_range"][1]}'
        )
        print(
            f'Active={summary["active"]}, eligible={summary["eligible"]}, '
            'names=uppercase'
        )


if __name__ == '__main__':
    main()
