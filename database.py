"""MongoDB data access layer for the SNPSU analytics application.

The collection schema is deliberately left unchanged. All functions here read or
write the existing ``students`` documents and convert Mongo ``ObjectId`` values
to strings before they reach Flask templates.
"""

import os
import re
from datetime import datetime

from pymongo import MongoClient, errors
import pandas as pd

# MongoDB connection details
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/bigdata')
DB_NAME = os.environ.get('MONGO_DB_NAME', 'bigdata')
COLLECTION_NAME = 'students'

# Sentinel used by the Data Explorer to request the curated import order
# (MCA first) instead of a plain field sort.
CURATED_SORT = 'record_order'

_client = None


def normalize_name(value):
    """Return a student name as one uppercased display string."""
    if value is None:
        return ''
    try:
        if value != value:  # NaN and pd.NA
            return ''
    except (TypeError, ValueError):
        pass
    return ' '.join(str(value).split()).upper()


def get_client():
    """Get or create a MongoDB client."""
    global _client
    if _client is None:
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    return _client


def get_collection():
    client = get_client()
    db = client[DB_NAME]
    return db[COLLECTION_NAME]


def init_database():
    """Ensure indexes exist and seed the collection only when it is empty."""
    coll = get_collection()

    try:
        coll.create_index('student_id', unique=True)
    except Exception:
        # An existing index is sufficient; startup should not fail here.
        pass

    if coll.count_documents({}) == 0:
        sample_students = [
            {
                'student_id': 'CS2023001',
                'name': 'JOHN DOE',
                'department': 'Computer Science',
                'semester': 3,
                'cgpa': 8.5,
                'attendance_percentage': 92.5,
                'status': 'Active',
                'eligible_next_sem': 'Eligible',
                'enrollment_date': datetime.now().strftime('%Y-%m-%d'),
                'email': 'john@college.edu',
                'phone': '9876543210',
                'address': 'Delhi'
            },
            {
                'student_id': 'CS2023002',
                'name': 'JANE SMITH',
                'department': 'Computer Science',
                'semester': 3,
                'cgpa': 7.8,
                'attendance_percentage': 88.0,
                'status': 'Active',
                'eligible_next_sem': 'Eligible',
                'enrollment_date': datetime.now().strftime('%Y-%m-%d'),
                'email': 'jane@college.edu',
                'phone': '9876543211',
                'address': 'Mumbai'
            },
            {
                'student_id': 'CS2023003',
                'name': 'BOB WILSON',
                'department': 'Computer Science',
                'semester': 3,
                'cgpa': 3.2,
                'attendance_percentage': 22.0,
                'status': 'Inactive',
                'eligible_next_sem': 'Not Eligible',
                'enrollment_date': datetime.now().strftime('%Y-%m-%d'),
                'email': 'bob@college.edu',
                'phone': '9876543212',
                'address': 'Chennai'
            },
            {
                'student_id': 'IT2023001',
                'name': 'ALICE BROWN',
                'department': 'Information Technology',
                'semester': 4,
                'cgpa': 9.1,
                'attendance_percentage': 95.0,
                'status': 'Active',
                'eligible_next_sem': 'Eligible',
                'enrollment_date': datetime.now().strftime('%Y-%m-%d'),
                'email': 'alice@college.edu',
                'phone': '9876543213',
                'address': 'Bangalore'
            },
            {
                'student_id': 'IT2023002',
                'name': 'MIKE DAVIS',
                'department': 'Information Technology',
                'semester': 4,
                'cgpa': 3.8,
                'attendance_percentage': 20.5,
                'status': 'Inactive',
                'eligible_next_sem': 'Not Eligible',
                'enrollment_date': datetime.now().strftime('%Y-%m-%d'),
                'email': 'mike@college.edu',
                'phone': '9876543214',
                'address': 'Kolkata'
            }
        ]
        coll.insert_many(sample_students)


def _serialize(doc):
    """Return a template-safe copy of a Mongo document."""
    if not doc:
        return None
    result = dict(doc)
    result['_id'] = str(result.get('_id', ''))
    if 'name' in result:
        result['name'] = normalize_name(result['name'])
    return result


def _record_rank(doc):
    """Return the numeric part of an MG-style ID, or a large fallback."""
    match = re.match(r'^MG(\d+)$', str(doc.get('_id', '')))
    return int(match.group(1)) if match else 10 ** 9


def _build_query(department=None, semester=None, status=None, eligibility=None,
                 search=None, q=None):
    """Build a parametrized MongoDB query from the supported filters."""
    query = {}

    if department:
        query['department'] = department

    if semester not in (None, ''):
        try:
            query['semester'] = int(semester)
        except (TypeError, ValueError):
            # An invalid semester should simply not restrict the result set.
            pass

    if status:
        query['status'] = status
    if eligibility:
        query['eligible_next_sem'] = eligibility

    term = search if search not in (None, '') else q
    if term:
        # Escape user input so regex metacharacters are treated literally.
        pattern = re.escape(str(term).strip())
        query['$or'] = [
            {'name': {'$regex': pattern, '$options': 'i'}},
            {'student_id': {'$regex': pattern, '$options': 'i'}}
        ]

    return query


def insert_student(student_doc):
    """Insert a student document. Raises ValueError if student_id exists."""
    coll = get_collection()
    if coll.find_one({'student_id': student_doc.get('student_id')}):
        raise ValueError('Student ID already exists')
    try:
        coll.insert_one(student_doc)
    except errors.DuplicateKeyError:
        raise ValueError('Student ID already exists')


def get_student(student_id):
    """Return one student by student_id, or None."""
    return _serialize(get_collection().find_one({'student_id': student_id}))


def student_id_exists(student_id, exclude=None):
    coll = get_collection()
    if student_id == exclude:
        return False
    if not exclude:
        return coll.find_one({'student_id': student_id}, {'_id': 1}) is not None

    current = coll.find_one({'student_id': exclude}, {'_id': 1})
    if not current:
        return coll.find_one({'student_id': student_id}, {'_id': 1}) is not None
    return coll.find_one({
        'student_id': student_id,
        '_id': {'$ne': current['_id']}
    }, {'_id': 1}) is not None


def update_student(student_id, changes):
    """Update an existing student. ``student_id`` and ``_id`` are immutable."""
    updates = {
        key: value for key, value in changes.items()
        if key not in ('_id', 'student_id')
    }
    if not updates:
        return False
    result = get_collection().update_one(
        {'student_id': student_id},
        {'$set': updates}
    )
    return result.matched_count > 0


def find_students(department=None, semester=None, status=None, eligibility=None,
                  search=None, q=None, limit=None, skip=None,
                  sort_field=None, sort_dir='asc'):
    """Return student dicts matching the supplied filters.

    The original signature (department, semester, status) remains compatible.
    ``sort_field`` is applied only when the caller has already whitelisted it.
    """
    coll = get_collection()
    query = _build_query(
        department=department,
        semester=semester,
        status=status,
        eligibility=eligibility,
        search=search,
        q=q
    )

    if sort_field == CURATED_SORT:
        # MG01 … MG9 do not sort correctly as strings, so rank numerically.
        docs = [_serialize(doc) for doc in coll.find(query)]
        docs.sort(key=_record_rank)
        start = int(skip) if skip else 0
        end = start + int(limit) if limit else None
        return docs[start:end]

    if sort_field:
        direction = -1 if str(sort_dir).lower() == 'desc' else 1
        cursor = coll.find(query).sort(sort_field, direction)
    else:
        cursor = coll.find(query).sort([
            ('department', 1),
            ('semester', 1),
            ('cgpa', -1)
        ])

    if skip:
        cursor = cursor.skip(int(skip))
    if limit:
        cursor = cursor.limit(int(limit))

    return [_serialize(doc) for doc in cursor]


def count_students(department=None, semester=None, status=None, eligibility=None,
                   search=None, q=None):
    """Count students matching the same filters used by ``find_students``."""
    query = _build_query(
        department=department,
        semester=semester,
        status=status,
        eligibility=eligibility,
        search=search,
        q=q
    )
    return get_collection().count_documents(query)


def get_students_dataframe():
    """Return all students as a pandas DataFrame."""
    docs = [_serialize(doc) for doc in get_collection().find({})]
    if not docs:
        return pd.DataFrame()
    return pd.DataFrame(docs)


def delete_student(student_id):
    result = get_collection().delete_one({'student_id': student_id})
    return result.deleted_count


def get_departments():
    """Return sorted, non-empty department names present in the collection."""
    values = get_collection().distinct('department')
    return sorted({str(v).strip() for v in values if str(v or '').strip()})


def get_semesters():
    """Return sorted numeric semesters present in the collection."""
    values = get_collection().distinct('semester')
    semesters = set()
    for value in values:
        try:
            semesters.add(int(value))
        except (TypeError, ValueError):
            continue
    return sorted(semesters) if semesters else list(range(1, 9))


def get_data_quality():
    """Return counts of missing or duplicated source values."""
    docs = list(get_collection().find({}, {
        'student_id': 1,
        'department': 1,
        'cgpa': 1,
        'attendance_percentage': 1
    }))

    def missing(value):
        if value is None or str(value).strip() == '':
            return True
        try:
            float(value)
            return False
        except (TypeError, ValueError):
            return True

    ids = [str(doc.get('student_id', '')) for doc in docs]
    return {
        'missing_cgpa': sum(1 for doc in docs if missing(doc.get('cgpa'))),
        'missing_attendance': sum(
            1 for doc in docs if missing(doc.get('attendance_percentage'))
        ),
        'missing_department': sum(
            1 for doc in docs if not str(doc.get('department') or '').strip()
        ),
        'duplicate_ids': len(ids) - len(set(ids))
    }
