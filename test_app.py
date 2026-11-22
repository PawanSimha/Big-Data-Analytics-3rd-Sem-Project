"""Deterministic route, CRUD and data-accuracy checks for SNPSU."""

import csv
import io
import json
import re
import sys
from urllib.parse import quote

from openpyxl import load_workbook

from app import app
from database import delete_student, get_departments, get_student, get_students_dataframe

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


def main():
    delete_student(TEMP_ID)
    client = app.test_client()

    print('\nTemplate compilation')
    names = app.jinja_env.list_templates()
    for name in names:
        app.jinja_env.get_template(name)
    check(len(names) >= 12, f'compiled {len(names)} templates')

    print('\nCore routes')
    response = client.get('/')
    check(response.status_code == 302, '/ redirects to the dashboard')

    pages = [
        '/dashboard', '/students', '/students/add', '/analytics',
        '/attendance', '/reports', '/settings', '/spark-charts'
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
        'semesters', 'status', 'eligibility', 'departments', 'attendance_dist'
    )), 'dashboard chart payload contains all required datasets')
    check(sum(chart_data['status']['values']) == stats['total_students'],
          'status chart counts sum to the database total')
    check(sum(chart_data['eligibility']['values']) == stats['total_students'],
          'eligibility chart counts sum to the database total')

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
    check('scatter' in analytics_data and 'cgpa_dist' in analytics_data,
          'analytics chart payload renders real data')

    attendance_html = client.get('/attendance').data.decode()
    attendance_data = json_block(attendance_html, 'snpsu-attendance-data')
    check('distribution' in attendance_data and 'departments' in attendance_data,
          'attendance chart payload renders real data')

    reports_html = client.get('/reports').data.decode()
    reports_data = json_block(reports_html, 'snpsu-reports-data')
    check('status' in reports_data and 'departments' in reports_data,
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

    no_token_client = app.test_client()
    no_token_client.get('/students/add')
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
    check(get_student(TEMP_ID) is not None, 'new record exists in MongoDB')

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
