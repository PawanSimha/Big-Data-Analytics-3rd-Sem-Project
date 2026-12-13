"""Batch analytics chart generator.

Reads student data from MongoDB, either directly with pandas/pymongo (fast path)
or through the MongoDB Spark Connector, and saves statistical PNG charts to
``static/images/spark``. The chart set includes department comparisons, trends,
scatter plots, seeded histograms, violin plots, box plots and a heatmap.
"""
import argparse
import os
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from pyspark.sql import SparkSession

# Use env vars set by the app
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/bigdata')
DB_NAME = os.environ.get('MONGO_DB_NAME', 'bigdata')
COLLECTION_NAME = os.environ.get('MONGO_COLLECTION', 'students')

# Default package; change if your Spark/Scala version differs
MONGO_SPARK_PACKAGE = os.environ.get(
    'MONGO_SPARK_PACKAGE',
    'org.mongodb.spark:mongo-spark-connector_2.12:3.0.1'
)

sns.set_theme(style='whitegrid', context='notebook')
plt.rcParams.update({
    'figure.dpi': 120,
    'savefig.dpi': 150,
    'axes.titlesize': 14,
    'axes.titleweight': 'bold',
    'axes.labelsize': 11,
    'xtick.labelsize': 10,
    'ytick.labelsize': 10,
    'axes.spines.top': False,
    'axes.spines.right': False,
})

PALETTE = sns.color_palette('colorblind', n_colors=7).as_hex()
COHORT_ORDER = ['Low', 'Average', 'High']
COHORT_COLORS = {
    'Low': '#B42318',
    'Average': '#D97706',
    'High': '#2563EB',
}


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


def cohort_of(value):
    cgpa = float(value)
    if cgpa < 4.0:
        return 'Low'
    if cgpa < 8.5:
        return 'Average'
    return 'High'


def prepare_frame(df_pd):
    """Coerce the small pandas frame into stable numeric display columns."""
    df = df_pd.copy()
    for column in [
        'department', 'cgpa', 'student_id', 'status', 'eligible_next_sem',
        'semester', 'attendance_percentage'
    ]:
        if column not in df.columns:
            df[column] = None
    df['cgpa'] = pd.to_numeric(df['cgpa'], errors='coerce').fillna(0.0).clip(0, 10)
    df['attendance_percentage'] = (
        pd.to_numeric(df['attendance_percentage'], errors='coerce')
        .fillna(0.0).clip(0, 100)
    )
    df['semester'] = pd.to_numeric(df['semester'], errors='coerce').fillna(0).astype(int)
    df['status'] = df['status'].fillna('Active')
    df['eligible_next_sem'] = df['eligible_next_sem'].fillna('Eligible')
    df['cohort'] = df['cgpa'].apply(cohort_of)
    return df


def department_cgpa_chart(df_pd, outpath):
    stats = df_pd.groupby('department').agg(
        avg_cgpa=('cgpa', 'mean'), students=('student_id', 'count')
    ).sort_values('avg_cgpa', ascending=True)

    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.barh(stats.index, stats['avg_cgpa'], color=PALETTE[0])
    ax.set_xlim(0, 10)
    ax.set_xlabel('Average CGPA')
    ax.set_ylabel('Department')
    ax.set_title('Department performance, ranked by average CGPA')
    for bar, count in zip(bars, stats['students']):
        ax.text(
            bar.get_width() + 0.12, bar.get_y() + bar.get_height() / 2,
            f'{count} students', va='center', fontsize=9, color='#475569'
        )
    save_fig(fig, outpath)


def status_bar_chart(df_pd, outpath):
    counts = df_pd['status'].value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(7, 5))
    bars = ax.bar(counts.index, counts.values, color=[PALETTE[2], PALETTE[3]])
    ax.set_title('Student status')
    ax.set_ylabel('Students')
    ax.bar_label(bars, padding=3, fmt='%d')
    save_fig(fig, outpath)


def eligibility_bar_chart(df_pd, outpath):
    counts = df_pd['eligible_next_sem'].value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(7, 5))
    bars = ax.bar(counts.index, counts.values, color=[PALETTE[2], PALETTE[3]])
    ax.set_title('Eligibility for the next semester')
    ax.set_ylabel('Students')
    ax.bar_label(bars, padding=3, fmt='%d')
    save_fig(fig, outpath)


def semester_trend_chart(df_pd, outpath):
    sem = df_pd.groupby('semester').agg(
        avg_cgpa=('cgpa', 'mean'),
        avg_attendance=('attendance_percentage', 'mean')
    ).sort_index()

    # Small multiples avoid implying that the two different scales are linked.
    fig, axes = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    axes[0].plot(sem.index, sem['avg_cgpa'], marker='o', color=PALETTE[0], linewidth=2)
    axes[0].set_ylabel('Average CGPA')
    axes[0].set_title('Semester performance trend')
    axes[1].plot(sem.index, sem['avg_attendance'], marker='s', color=PALETTE[1], linewidth=2)
    axes[1].set_ylabel('Average attendance %')
    axes[1].set_xlabel('Semester')
    axes[1].set_xticks(sem.index)
    fig.tight_layout()
    save_fig(fig, outpath)


def scatter_cgpa_attendance(df_pd, outpath):
    fig, ax = plt.subplots(figsize=(9, 6))
    for cohort in COHORT_ORDER:
        subset = df_pd[df_pd['cohort'] == cohort]
        ax.scatter(
            subset['attendance_percentage'], subset['cgpa'],
            label=cohort, color=COHORT_COLORS[cohort], alpha=0.65, s=42
        )
    ax.set_xlabel('Attendance %')
    ax.set_ylabel('CGPA')
    ax.set_title('Attendance against CGPA by performance cohort')
    ax.legend(title='Cohort', frameon=False)
    save_fig(fig, outpath)


def violin_metric_chart(df_pd, outpath, metric, title, ylabel):
    order = df_pd.groupby('department')[metric].mean().sort_values(ascending=False).index
    fig, ax = plt.subplots(figsize=(11, 6))
    sns.violinplot(
        data=df_pd, x='department', y=metric, order=order,
        hue='department', palette=PALETTE, legend=False,
        inner='quartile', cut=0, ax=ax
    )
    ax.set_title(title)
    ax.set_xlabel('Department')
    ax.set_ylabel(ylabel)
    ax.tick_params(axis='x', rotation=35)
    fig.tight_layout()
    save_fig(fig, outpath)


def violin_cgpa_chart(df_pd, outpath):
    violin_metric_chart(
        df_pd, outpath, 'cgpa',
        'CGPA distribution by department', 'CGPA'
    )


def violin_attendance_chart(df_pd, outpath):
    violin_metric_chart(
        df_pd, outpath, 'attendance_percentage',
        'Attendance distribution by department', 'Attendance %'
    )


def cohort_box_chart(df_pd, outpath):
    fig, ax = plt.subplots(figsize=(8, 6))
    sns.boxplot(
        data=df_pd, x='cohort', y='cgpa', order=COHORT_ORDER,
        hue='cohort', palette=[COHORT_COLORS[c] for c in COHORT_ORDER],
        legend=False, ax=ax
    )
    ax.set_title('CGPA distribution by performance cohort')
    ax.set_xlabel('Cohort')
    ax.set_ylabel('CGPA')
    save_fig(fig, outpath)


def histogram_chart(df_pd, outpath, column, bins, title, xlabel):
    fig, ax = plt.subplots(figsize=(9, 6))
    values = df_pd[column]
    ax.hist(values, bins=bins, color=PALETTE[0], edgecolor='white', alpha=0.85)
    ax.axvline(values.mean(), color=PALETTE[3], linestyle='--', linewidth=1.5,
               label=f'Mean {values.mean():.2f}')
    ax.axvline(values.median(), color=PALETTE[2], linestyle=':', linewidth=1.5,
               label=f'Median {values.median():.2f}')
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel('Students')
    ax.legend(frameon=False)
    save_fig(fig, outpath)


def heatmap_chart(df_pd, outpath):
    pivot = df_pd.pivot_table(
        index='department', columns='semester', values='cgpa', aggfunc='mean'
    )
    order = df_pd.groupby('department')['cgpa'].mean().sort_values(ascending=False).index
    pivot = pivot.reindex(order)
    fig, ax = plt.subplots(figsize=(9, 6))
    sns.heatmap(
        pivot, annot=True, fmt='.2f', cmap='Blues', linewidths=0.5,
        cbar_kws={'label': 'Average CGPA'}, ax=ax
    )
    ax.set_title('Average CGPA by department and semester')
    ax.set_xlabel('Semester')
    ax.set_ylabel('Department')
    fig.tight_layout()
    save_fig(fig, outpath)


def cohort_department_chart(df_pd, outpath):
    pivot = pd.crosstab(df_pd['department'], df_pd['cohort'])
    pivot = pivot.reindex(columns=[c for c in COHORT_ORDER if c in pivot.columns], fill_value=0)
    order = df_pd.groupby('department')['cgpa'].mean().sort_values(ascending=False).index
    pivot = pivot.reindex(order)
    fig, ax = plt.subplots(figsize=(10, 6))
    pivot.plot(
        kind='barh', stacked=True, ax=ax,
        color=[COHORT_COLORS[c] for c in pivot.columns]
    )
    ax.set_title('Performance cohorts by department')
    ax.set_xlabel('Students')
    ax.set_ylabel('Department')
    ax.legend(title='Cohort', frameon=False)
    fig.tight_layout()
    save_fig(fig, outpath)


def generate_all_charts(df_pd, outdir, suffix=''):
    """Generate the full chart set for one prepared pandas frame."""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    os.makedirs(outdir, exist_ok=True)

    jobs = (
        ('department_cgpa', department_cgpa_chart),
        ('status_distribution', status_bar_chart),
        ('eligibility_distribution', eligibility_bar_chart),
        ('semester_trend', semester_trend_chart),
        ('cgpa_attendance_scatter', scatter_cgpa_attendance),
        ('cgpa_violin', violin_cgpa_chart),
        ('attendance_violin', violin_attendance_chart),
        ('cohort_box', cohort_box_chart),
        ('cgpa_histogram', lambda frame, path: histogram_chart(
            frame, path, 'cgpa', 20, 'CGPA histogram', 'CGPA'
        )),
        ('attendance_histogram', lambda frame, path: histogram_chart(
            frame, path, 'attendance_percentage', 20,
            'Attendance histogram', 'Attendance %'
        )),
        ('department_semester_heatmap', heatmap_chart),
        ('department_cohort_stacked', cohort_department_chart),
    )

    for label, function in jobs:
        filename = f'{label}{suffix}_{timestamp}.png'
        function(df_pd, os.path.join(outdir, filename))
    print(f'Generated {len(jobs)} charts in {outdir}')


def generate_from_pandas(outdir):
    """Fast generation path: read data via the database helper and plot now."""
    from database import get_students_dataframe

    df_pd = prepare_frame(get_students_dataframe())
    if df_pd.empty:
        print('No data found for fast generation')
        return
    generate_all_charts(df_pd, outdir, suffix='_fast')


def main(outdir='static/images/spark', use_fast=False):
    """Main entry. If use_fast=True, skip Spark and read MongoDB with pymongo."""
    os.makedirs(outdir, exist_ok=True)

    if use_fast:
        print('Running fast generation (pandas/pymongo)')
        generate_from_pandas(outdir)
        return

    spark = get_spark()
    print('Spark session started')

    df = load_students(spark)
    if df.rdd.isEmpty():
        print('No student data found in MongoDB collection')
        spark.stop()
        return

    # The full dataset is small enough to convert for statistical plotting.
    df_pd = prepare_frame(df.toPandas())
    generate_all_charts(df_pd, outdir)
    spark.stop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='Generate analytics charts using PySpark and MongoDB'
    )
    parser.add_argument(
        '--outdir', default='static/images/spark',
        help='Output directory for generated charts'
    )
    parser.add_argument(
        '--fast', action='store_true',
        help='Use fast pandas-based mode (no Spark)'
    )
    args = parser.parse_args()
    main(outdir=args.outdir, use_fast=args.fast)
