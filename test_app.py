"""Deterministic route, CRUD and data-accuracy checks for SNPSU."""

import csv
import io
import json
import re
import sys
from urllib.parse import quote

from openpyxl import load_workbook

from app import ADMIN_PASSWORD, ADMIN_USERNAME, app
from database import (
    delete_student,
    get_collection,
    get_departments,
    get_student,
    get_students_dataframe
)

TEMP_ID = 'AUDITTEST999'


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f'  PASS  {label}')


def csrf_from(html):
    match = re.search(r'name="csrf-token" content="([^"]+)"', html)
    if not match:
        raise AssertionError('CSRF token meta tag missing')
    return match.group(1)


def json_block(html, element_id):
    match = re.search(
        r'<script id="' + re.escape(element_id) +
        r'" type="application/json">(.*?)</script>',
        html,
        re.S
    )
    if not match:
        raise AssertionError(f'{element_id} is missing')
    return json.loads(match.group(1))


def sign_in(client, username=ADMIN_USERNAME, password=ADMIN_PASSWORD, next_path='/dashboard'):
    """Authenticate a test client using a fresh CSRF token."""
    token = csrf_from(client.get('/login').data.decode())
    return client.post('/login', data={
        '_csrf_token': token,
        'username': username,
        'password': password,
        'next': next_path
    })


def main():
    delete_student(TEMP_ID)
    client = app.test_client()

    print('\nTemplate compilation')
    names = app.jinja_env.list_templates()
    for name in names:
        app.jinja_env.get_template(name)
    check(len(names) >= 12, f'compiled {len(names)} templates')

    print('\nAuthentication')
    anonymous = app.test_client()
    protected = anonymous.get('/dashboard')
    check(protected.status_code == 302, 'protected page redirects an anonymous visitor')
    check('/login?' in protected.headers.get('Location', ''),
          'anonymous redirect targets the sign-in page')

    signin_page = anonymous.get('/login')
    signin_html = signin_page.data.decode()
    check(signin_page.status_code == 200 and 'Sign in to continue' in signin_html,
          'sign-in page renders for anonymous visitors')
    check(ADMIN_PASSWORD not in signin_html, 'password is never rendered on the sign-in page')

    login_token = csrf_from(signin_html)
    no_csrf = app.test_client().post('/login', data={
        'username': ADMIN_USERNAME, 'password': ADMIN_PASSWORD
    })
    check(no_csrf.status_code == 400, 'sign-in POST requires a CSRF token')

    rejected = anonymous.post('/login', data={
        '_csrf_token': login_token,
        'username': ADMIN_USERNAME,
        'password': 'definitely-wrong'
    })
    check(rejected.status_code == 200 and 'incorrect' in rejected.data.decode(),
          'invalid credentials show a generic error without signing in')
    check(anonymous.get('/dashboard').status_code == 302,
          'failed sign-in does not grant access')

    signed_in = sign_in(client)
    check(signed_in.status_code == 302 and
          signed_in.headers.get('Location', '').endswith('/dashboard'),
          'valid credentials redirect to the dashboard')
    check(client.get('/dashboard').status_code == 200,
          'authenticated session can open the dashboard')
    check(ADMIN_USERNAME in client.get('/dashboard').data.decode(),
          'signed-in username appears in the workspace shell')

    print('\nCore routes')
    response = client.get('/')
    check(response.status_code == 302, '/ redirects to the dashboard')

    pages = [
        '/dashboard', '/students', '/students/add', '/analytics',
        '/attendance', '/reports', '/settings', '/spark-charts', '/data'
    ]
    for path in pages:
        response = client.get(path)
        check(response.status_code == 200, f'{path} returns 200')

    dashboard_html = client.get('/dashboard').data.decode()
    token = csrf_from(dashboard_html)
    check('Overview of student academic performance' in dashboard_html,
          'dashboard renders the new page hierarchy')

    print('\nData accuracy')
    stats_response = client.get('/api/stats')
    check(stats_response.status_code == 200, '/api/stats returns 200')
    stats = stats_response.get_json()
    check(stats['total_students'] == stats['active_students'] + stats['inactive_students'],
          'total students equals active plus inactive')
    check(stats['total_students'] == stats['eligible_students'] + stats['not_eligible_students'],
          'total students equals eligible plus not eligible')
    check(stats['total_students'] == len(get_students_dataframe()),
          'dashboard total matches database document count')
    check(str(stats['total_students']) in dashboard_html,
          'dashboard displays the database total')

    chart_data = json_block(dashboard_html, 'snpsu-dashboard-data')
    check(all(key in chart_data for key in (
        'semesters', 'status', 'eligibility', 'departments', 'attendance_dist',
        'cohorts', 'department_cohorts', 'leaders', 'laggards',
        'cgpa_histogram', 'attendance_histogram'
    )), 'dashboard chart payload contains all required datasets')
    check(sum(chart_data['status']['values']) == stats['total_students'],
          'status chart counts sum to the database total')
    check(sum(chart_data['eligibility']['values']) == stats['total_students'],
          'eligibility chart counts sum to the database total')
    check(sum(chart_data['cohorts']['values']) == stats['total_students'],
          'performance cohorts sum to the database total')
    check(len(chart_data['leaders']) == 8 and len(chart_data['laggards']) == 8,
          'ranking charts provide eight named students each')
    check(all(row['name'] == row['name'].upper() for row in chart_data['leaders']),
          'ranking chart names are uppercase')
    check(len(chart_data['cgpa_histogram']['labels']) == 20,
          'CGPA histogram uses twenty fine-grained bins')

    print('\nFilters and empty states')
    departments = get_departments()
    check(bool(departments), 'departments are available from the database')
    filtered = client.get(f'/students?department={departments[0].replace(" ", "%20")}')
    check(filtered.status_code == 200, 'department filter returns 200')
    check(departments[0] in filtered.data.decode(), 'filtered department appears in results')

    no_students = client.get('/students?q=NoSuchStudentZZZ')
    check('No students found' in no_students.data.decode(), 'student empty state renders')
    no_analytics = client.get('/analytics?department=NoSuchDepartmentZZZ')
    check('No analytics data' in no_analytics.data.decode(), 'analytics empty state renders')
    no_reports = client.get('/reports?department=NoSuchDepartmentZZZ')
    check('No report results' in no_reports.data.decode(), 'reports empty state renders')

    analytics_html = client.get('/analytics').data.decode()
    analytics_data = json_block(analytics_html, 'snpsu-analytics-data')
    check(all(key in analytics_data for key in (
        'scatter', 'cgpa_dist', 'cohorts', 'cgpa_histogram', 'plotly'
    )), 'analytics chart payload renders real data')
    check(all(key in analytics_data['plotly'] for key in (
        'departments', 'cgpa_by_department', 'attendance_by_department',
        'cgpa_by_cohort', 'heatmap_cgpa'
    )), 'analytics payload includes violin, box and heatmap inputs')
    check('plotly.min.js' in analytics_html and 'violinCgpaChart' in analytics_html
          and 'heatmapChart' in analytics_html,
          'analytics page loads Plotly and renders statistical chart containers')

    attendance_html = client.get('/attendance').data.decode()
    attendance_data = json_block(attendance_html, 'snpsu-attendance-data')
    check(all(key in attendance_data for key in (
        'distribution', 'departments', 'attendance_histogram'
    )), 'attendance chart payload renders real data')

    reports_html = client.get('/reports').data.decode()
    reports_data = json_block(reports_html, 'snpsu-reports-data')
    check('status' in reports_data and 'departments' in reports_data
          and 'department_cohorts' in reports_data,
          'reports chart payload renders real data')

    print('\nExports and auxiliary endpoints')
    csv_response = client.get('/export-csv')
    check(csv_response.status_code == 200, '/export-csv returns 200')
    check('text/csv' in csv_response.headers.get('Content-Type', ''),
          'CSV export has the correct content type')
    disposition = csv_response.headers.get('Content-Disposition', '')
    check('attachment' in disposition and '.csv' in disposition,
          'CSV export sets a download filename')

    excel_response = client.get('/export-excel')
    check(excel_response.status_code == 200, '/export-excel returns 200')
    check('spreadsheetml' in excel_response.headers.get('Content-Type', ''),
          'Excel export has the correct content type')

    dept_query = 'department=' + quote(departments[0])
    filtered_csv = client.get('/export-csv?' + dept_query)
    csv_rows = list(csv.DictReader(io.StringIO(filtered_csv.data.decode('utf-8-sig'))))
    check(bool(csv_rows), 'filtered CSV export contains matching records')
    check(all(row['department'] == departments[0] for row in csv_rows),
          'CSV export honours the department filter')

    filtered_excel = client.get('/export-excel?' + dept_query)
    workbook = load_workbook(io.BytesIO(filtered_excel.data), read_only=True)
    sheet = workbook['Student Data']
    headers = [cell.value for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
    dept_index = headers.index('department')
    excel_departments = [
        row[dept_index].value for row in sheet.iter_rows(min_row=2, values_only=False)
    ]
    workbook.close()
    check(bool(excel_departments) and all(value == departments[0] for value in excel_departments),
          'Excel export honours the department filter')

    search_name = str(get_students_dataframe().iloc[0]['name'])
    searched_csv = client.get('/export-csv?q=' + quote(search_name))
    searched_rows = list(csv.DictReader(io.StringIO(searched_csv.data.decode('utf-8-sig'))))
    check(bool(searched_rows) and all(search_name.lower() in row['name'].lower()
                                      for row in searched_rows),
          'CSV export honours the student search filter')

    spark_data = client.get('/spark-charts/data')
    check(spark_data.status_code == 200 and spark_data.get_json().get('ok'),
          'spark chart data endpoint returns live aggregates')

    print('\nStudent profile')
    first = get_students_dataframe().iloc[0]
    first_id = str(first['student_id'])
    profile = client.get(f'/students/{first_id}')
    check(profile.status_code == 200, f'profile for {first_id} returns 200')
    check(first_id in profile.data.decode(), 'profile displays the requested student ID')
    profile_data = json_block(profile.data.decode(), 'snpsu-profile-data')
    check('student' in profile_data and 'cohort' in profile_data,
          'profile chart payload renders real comparisons')

    print('\nData Explorer')
    data_response = client.get('/data')
    data_html = data_response.data.decode()
    check(data_response.status_code == 200, '/data returns 200')
    check('Record table' in data_html and 'student_id' in data_html,
          'Data Explorer renders the raw record table')
    check('attendance_percentage' in data_html and 'Mongo ID' in data_html,
          'Data Explorer exposes every stored field')
    check(first_id in data_html, 'Data Explorer shows a real database student ID')
    raw_rows = json_block(data_html, 'snpsu-raw-data')
    check(bool(raw_rows) and all(key in raw_rows[0] for key in ('student_id', '_id', 'email')),
          'raw JSON payload comes from the stored documents')
    check('••••••••' in data_html, 'contact values are masked by default')
    check('About this data' in data_html and 'students data.xlsx' in data_html,
          'Data Explorer explains real versus demonstration fields')
    check('ordered by import order (MCA first)' in data_html,
          'Data Explorer labels the curated default order')

    filtered_data = client.get('/data?department=' + quote(departments[0]))
    check(filtered_data.status_code == 200 and departments[0] in filtered_data.data.decode(),
          'Data Explorer honours the department filter')
    sorted_data = client.get('/data?sort=cgpa&dir=desc&per_page=6')
    check(sorted_data.status_code == 200 and
          'ordered by cgpa desc' in sorted_data.data.decode(),
          'Data Explorer applies whitelisted sorting and page size')
    check('No matching records' in client.get('/data?q=NoSuchStudentZZZ').data.decode(),
          'Data Explorer renders a clear empty state')
    check(anonymous.get('/data').status_code == 302,
          'Data Explorer is protected by the admin gate')

    print('\nImported dataset')
    collection = get_collection()
    total = collection.count_documents({})
    check(total == 655, 'collection contains all 655 imported students')
    expected_ids = {f'MG{number:02d}' for number in range(1, total + 1)}
    actual_ids = {str(doc['_id']) for doc in collection.find({}, {'_id': 1})}
    check(actual_ids == expected_ids, 'Mongo IDs run from MG01 to MG655')
    check(collection.count_documents({'semester': {'$nin': [1, 3, 5, 7]}}) == 0,
          'every semester is one of 1, 3, 5 or 7')
    check(collection.count_documents({'department': 'MCA'}) == 198,
          'MCA retains both intake batches (198 students)')
    first_doc = collection.find({}).sort('_id', 1).limit(1).next()
    check(first_doc['department'] == 'MCA' and str(first_doc['_id']) == 'MG01',
          'the first stored record is an MCA student')
    default_rows = json_block(data_html, 'snpsu-raw-data')
    check(all(row['department'] == 'MCA' for row in default_rows),
          'the default table opens with MCA students')
    check(default_rows[0]['_id'] == 'MG01',
          'the default table starts at MG01')
    check(all(row['name'] == row['name'].upper() for row in default_rows),
          'Data Explorer names are uppercase')
    stored_names = [doc['name'] for doc in collection.find({}, {'name': 1})]
    check(all(name == name.upper() for name in stored_names),
          'every stored student name is uppercase')

    cgpas = [float(doc['cgpa']) for doc in collection.find({}, {'cgpa': 1})]
    attendance = [
        float(doc['attendance_percentage'])
        for doc in collection.find({}, {'attendance_percentage': 1})
    ]
    high = sum(1 for value in cgpas if value >= 8.5)
    average = sum(1 for value in cgpas if 4.0 <= value < 8.5)
    low = sum(1 for value in cgpas if value < 4.0)
    check(high >= 150 and average >= 250 and low >= 80,
          f'dataset includes high={high}, average={average}, low={low} cohorts')
    check(min(cgpas) <= 1.5 and max(cgpas) >= 9.7,
          'CGPA range includes very low and very high performers')
    check(min(attendance) <= 15 and max(attendance) >= 95,
          'attendance range is wide enough for a non-flat histogram')

    print('\nValidation and CSRF')
    invalid = client.post('/students/add', data={
        '_csrf_token': token,
        'student_id': 'KEEPME',
        'name': '',
        'department': '',
        'semester': '',
        'cgpa': '',
        'attendance': ''
    })
    invalid_html = invalid.data.decode()
    check(invalid.status_code == 200, 'invalid form re-renders instead of crashing')
    check('Student ID is required.' in invalid_html or 'Full name is required.' in invalid_html,
          'validation errors appear inline')
    check('value="KEEPME"' in invalid_html, 'invalid form preserves entered values')

    check(anonymous.post('/students/add', data={'student_id': 'NOPE'}).status_code == 302,
          'anonymous state-changing requests are redirected before CSRF checks')

    no_token_client = app.test_client()
    sign_in(no_token_client)
    rejected = no_token_client.post('/students/add', data={'student_id': 'NOPE'})
    check(rejected.status_code == 400, 'POST without CSRF token is rejected with 400')
    check('Invalid request' in rejected.data.decode(), '400 uses the user-friendly error page')

    rejected_json = no_token_client.post('/spark-charts/generate', json={'mode': 'fast'})
    check(rejected_json.status_code == 400,
          'JSON POST without CSRF header is rejected with 400')

    print('\nCRUD lifecycle')
    add_data = {
        '_csrf_token': token,
        'student_id': TEMP_ID,
        'name': 'Audit Temp Student',
        'email': 'audit@college.edu',
        'phone': '9876543210',
        'address': 'Test campus',
        'department': departments[0],
        'semester': '1',
        'cgpa': '7.50',
        'attendance': '80.0'
    }
    added = client.post('/students/add', data=add_data, follow_redirects=True)
    check(added.status_code == 200, 'valid add redirects to profile')
    check('Student added successfully.' in added.data.decode(), 'add success flash renders')
    added_doc = get_student(TEMP_ID)
    check(added_doc is not None, 'new record exists in MongoDB')
    check(added_doc['name'] == 'AUDIT TEMP STUDENT',
          'new records are normalized to uppercase on save')

    legacy_get = client.get(f'/delete-student/{TEMP_ID}', follow_redirects=True)
    check(get_student(TEMP_ID) is not None, 'legacy GET delete does not remove a record')
    check('Deletion must be confirmed' in legacy_get.data.decode(),
          'legacy GET delete explains that confirmation is required')

    edit_data = dict(add_data)
    edit_data.update({'cgpa': '8.00', 'attendance': '90.0'})
    edited = client.post(f'/students/{TEMP_ID}/edit', data=edit_data, follow_redirects=True)
    check(edited.status_code == 200, 'valid edit redirects to profile')
    check('Student updated successfully.' in edited.data.decode(), 'edit success flash renders')
    updated = get_student(TEMP_ID)
    check(updated['cgpa'] == 8.0 and updated['status'] == 'Active',
          'edit writes numeric and derived values correctly')

    deleted = client.post(f'/students/{TEMP_ID}/delete', data={'_csrf_token': token})
    check(deleted.status_code == 302, 'delete redirects after confirmation')
    check(get_student(TEMP_ID) is None, 'delete removes the record from MongoDB')
    check(client.get(f'/students/{TEMP_ID}').status_code == 404,
          'deleted student profile returns 404')

    print('\nError handling')
    check(client.get('/definitely-not-a-route').status_code == 404, 'unknown route returns 404')
    check('Page not found' in client.get('/definitely-not-a-route').data.decode(),
          '404 uses the user-friendly error page')
    check(500 in app.error_handler_spec[None], 'a 500 error handler is registered')

    print('\nSign out')
    logout_token = csrf_from(client.get('/dashboard').data.decode())
    signed_out = client.post('/logout', data={'_csrf_token': logout_token})
    check(signed_out.status_code == 302 and '/login' in signed_out.headers.get('Location', ''),
          'sign out clears the session and returns to sign-in')
    check(client.get('/dashboard').status_code == 302,
          'signed-out session cannot reopen protected pages')

    print('\nAll checks passed.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'\nFAILED: {exc}', file=sys.stderr)
        delete_student(TEMP_ID)
        sys.exit(1)
    finally:
        delete_student(TEMP_ID)
