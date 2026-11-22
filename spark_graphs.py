"""Spark-based analytics script

Reads student data from MongoDB using the MongoDB Spark Connector, computes
aggregations and saves charts as PNG files under `static/images/spark`.

Notes:
- Recommended run with spark-submit to include the MongoDB Spark Connector:
  spark-submit --packages org.mongodb.spark:mongo-spark-connector_2.12:3.0.1 spark_graphs.py

- Alternatively, set SPARK_CONF to include the package, or edit the
  'MONGO_SPARK_PACKAGE' below to match your Spark/Scala version.

- For small datasets the script converts Spark DataFrames to pandas to use
  matplotlib for plotting. For larger datasets, adapt plotting to stream
  or sample data.
"""
import os
import argparse
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from pyspark.sql import SparkSession

# Use env vars set by the app
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/bigdata')
DB_NAME = os.environ.get('MONGO_DB_NAME', 'bigdata')
COLLECTION_NAME = os.environ.get('MONGO_COLLECTION', 'students')

# Default package; change if your Spark/Scala version differs
MONGO_SPARK_PACKAGE = os.environ.get('MONGO_SPARK_PACKAGE', 'org.mongodb.spark:mongo-spark-connector_2.12:3.0.1')


def get_spark(app_name='student_analytics'):
    spark = SparkSession.builder \
        .appName(app_name) \
        .config('spark.jars.packages', MONGO_SPARK_PACKAGE) \
        .config('spark.mongodb.read.connection.uri', f"{MONGO_URI}/{DB_NAME}.{COLLECTION_NAME}") \
        .getOrCreate()
    return spark


def load_students(spark):
    df = spark.read.format('mongo') \
        .option('uri', f"{MONGO_URI}/{DB_NAME}.{COLLECTION_NAME}") \
        .load()
    return df


def save_fig(fig, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, bbox_inches='tight', dpi=150)
    plt.close(fig)


# --- Fast path using pandas + pymongo ---

def generate_from_pandas(outdir):
    """Fast generation path: read data via the database helper and create charts immediately."""
    # Import at runtime to avoid circular import issues
    from database import get_students_dataframe
    df_pd = get_students_dataframe()
    if df_pd.empty:
        print('⚠️ No data found for fast generation')
        return

    # Ensure columns exist
    for col in ['department','cgpa','student_id','status','eligible_next_sem','semester','attendance_percentage']:
        if col not in df_pd.columns:
            df_pd[col] = None

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    os.makedirs(outdir, exist_ok=True)

    department_cgpa_chart(df_pd, os.path.join(outdir, f'department_cgpa_fast_{ts}.png'))
    status_pie_chart(df_pd, os.path.join(outdir, f'status_pie_fast_{ts}.png'))
    eligibility_bar_chart(df_pd, os.path.join(outdir, f'eligibility_bar_fast_{ts}.png'))
    semester_trend_chart(df_pd, os.path.join(outdir, f'semester_trend_fast_{ts}.png'))
    scatter_cgpa_attendance(df_pd, os.path.join(outdir, f'cgpa_attendance_scatter_fast_{ts}.png'))
    print(f"✅ Fast charts saved to {outdir}")


def department_cgpa_chart(df_pd, outpath):
    stats = df_pd.groupby('department').agg({'cgpa': 'mean', 'student_id': 'count'}).rename(columns={'cgpa':'avg_cgpa','student_id':'count'})
    stats = stats.sort_index()

    fig, ax1 = plt.subplots(figsize=(10, 6))
    ax1.plot(stats.index, stats['avg_cgpa'], marker='o', color='blue', label='Average CGPA')
    ax1.set_xlabel('Department')
    ax1.set_ylabel('Average CGPA', color='blue')

    ax2 = ax1.twinx()
    ax2.bar(stats.index, stats['count'], alpha=0.3, color='green', label='Student Count')
    ax2.set_ylabel('Student Count', color='green')

    plt.title('Department Performance (Average CGPA & Student Count)')
    fig.autofmt_xdate(rotation=45)

    save_fig(fig, outpath)


def status_pie_chart(df_pd, outpath):
    counts = df_pd['status'].value_counts()
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.pie(counts, labels=counts.index, autopct='%1.1f%%', colors=['#2ecc71', '#e74c3c'])
    ax.set_title('Student Status Distribution')
    save_fig(fig, outpath)


def eligibility_bar_chart(df_pd, outpath):
    counts = df_pd['eligible_next_sem'].value_counts()
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.bar(counts.index, counts.values, color=['#2ecc71', '#e74c3c'])
    ax.set_title('Eligibility for Next Semester')
    ax.set_ylabel('Number of Students')
    save_fig(fig, outpath)


def semester_trend_chart(df_pd, outpath):
    sem = df_pd.groupby('semester').agg({'cgpa': 'mean', 'attendance_percentage': 'mean'}).rename(columns={'cgpa':'avg_cgpa','attendance_percentage':'avg_attendance'})
    sem = sem.sort_index()

    fig, ax1 = plt.subplots(figsize=(10, 6))
    ax1.plot(sem.index, sem['avg_cgpa'], marker='o', color='blue', label='Average CGPA')
    ax1.set_xlabel('Semester')
    ax1.set_ylabel('Average CGPA', color='blue')

    ax2 = ax1.twinx()
    ax2.plot(sem.index, sem['avg_attendance'], marker='s', color='green', label='Average Attendance %')
    ax2.set_ylabel('Average Attendance %', color='green')

    plt.title('Semester-wise Performance Trend')
    save_fig(fig, outpath)


def scatter_cgpa_attendance(df_pd, outpath):
    fig, ax = plt.subplots(figsize=(8, 6))
    colors = df_pd['status'].map({'Active':'#2ecc71', 'Inactive':'#e74c3c'})
    ax.scatter(df_pd['cgpa'], df_pd['attendance_percentage'], c=colors, alpha=0.8, s=50)
    ax.set_xlabel('CGPA')
    ax.set_ylabel('Attendance %')
    ax.set_title('CGPA vs Attendance')
    save_fig(fig, outpath)


def main(outdir='static/images/spark', use_fast=False):
    """Main entry. If use_fast=True, generate charts quickly via pandas; else use Spark."""
    os.makedirs(outdir, exist_ok=True)

    if use_fast:
        print('⚡ Running fast generation (pandas/pymongo)')
        generate_from_pandas(outdir)
        return

    spark = get_spark()
    print('📡 Spark session started')

    df = load_students(spark)
    if df.rdd.isEmpty():
        print('⚠️ No student data found in MongoDB collection')
        spark.stop()
        return

    # For plotting we convert to pandas (ok for small datasets)
    df_pd = df.toPandas()
    # Ensure columns exist
    for col in ['department','cgpa','student_id','status','eligible_next_sem','semester','attendance_percentage']:
        if col not in df_pd.columns:
            df_pd[col] = None

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')

    department_cgpa_chart(df_pd, os.path.join(outdir, f'department_cgpa_{ts}.png'))
    status_pie_chart(df_pd, os.path.join(outdir, f'status_pie_{ts}.png'))
    eligibility_bar_chart(df_pd, os.path.join(outdir, f'eligibility_bar_{ts}.png'))
    semester_trend_chart(df_pd, os.path.join(outdir, f'semester_trend_{ts}.png'))
    scatter_cgpa_attendance(df_pd, os.path.join(outdir, f'cgpa_attendance_scatter_{ts}.png'))

    print(f"✅ Charts saved to {outdir}")
    spark.stop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Generate analytics charts using PySpark and MongoDB')
    parser.add_argument('--outdir', default='static/images/spark', help='Output directory for generated charts')
    parser.add_argument('--fast', action='store_true', help='Use fast pandas-based mode (no Spark)')
    args = parser.parse_args()
    main(outdir=args.outdir, use_fast=args.fast)
