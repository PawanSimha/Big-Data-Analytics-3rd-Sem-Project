/* Attendance page charts. */
(function () {
    "use strict";

    if (!window.SNPSU || !SNPSU.ready) return;
    var data = SNPSU.readJson("snpsu-attendance-data");
    if (!data) return;

    var P = SNPSU.palette;

    SNPSU.make("attendanceDistChart", {
        type: "bar",
        data: {
            labels: data.distribution.labels,
            datasets: [{
                label: "Students",
                data: data.distribution.values,
                backgroundColor: [P.danger, P.warning, P.primary, P.success],
                borderRadius: 4
            }]
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.categoryAxis({ ticks: { color: P.ink, font: { size: 11 } } }),
                y: SNPSU.valueAxis({ ticks: { precision: 0 } })
            }
        }
    });

    SNPSU.make("deptAttendanceChart", {
        type: "bar",
        data: {
            labels: data.departments.labels,
            datasets: [{
                label: "Average attendance %",
                data: data.departments.attendance,
                backgroundColor: data.departments.attendance.map(function (value) {
                    if (value < 25) return P.danger;
                    if (value < 60) return P.warning;
                    return P.success;
                }),
                borderRadius: 4
            }]
        },
        options: {
            indexAxis: "y",
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        afterLabel: function (ctx) {
                            return "Students: " + data.departments.counts[ctx.dataIndex];
                        }
                    }
                }
            },
            scales: {
                x: SNPSU.valueAxis({ max: 100 }),
                y: SNPSU.categoryAxis({ ticks: { color: P.ink, font: { size: 11 } } })
            }
        }
    });

    SNPSU.make("semesterAttendanceChart", {
        type: "line",
        data: {
            labels: data.semesters.labels.map(function (s) { return "Sem " + s; }),
            datasets: [{
                label: "Average attendance %",
                data: data.semesters.attendance,
                borderColor: P.primary,
                backgroundColor: P.primaryFill,
                fill: true,
                borderWidth: 2,
                pointRadius: 3,
                pointBackgroundColor: "#FFFFFF",
                pointBorderWidth: 2
            }]
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.categoryAxis(),
                y: SNPSU.valueAxis({ max: 100 })
            }
        }
    });

    SNPSU.make("attendanceHistogramChart", {
        type: "bar",
        data: {
            labels: data.attendance_histogram.labels,
            datasets: [{
                label: "Students",
                data: data.attendance_histogram.values,
                backgroundColor: P.violet,
                borderRadius: 3,
                maxBarThickness: 24
            }]
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.categoryAxis({
                    ticks: { color: P.slate, maxRotation: 50, minRotation: 35, font: { size: 9 } }
                }),
                y: SNPSU.valueAxis({ ticks: { precision: 0 } })
            }
        }
    });
})();
