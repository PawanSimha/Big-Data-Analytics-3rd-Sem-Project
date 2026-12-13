/* Dashboard charts. Data is rendered by Flask into #snpsu-dashboard-data. */
(function () {
    "use strict";

    if (!window.SNPSU || !SNPSU.ready) return;
    var data = SNPSU.readJson("snpsu-dashboard-data");
    if (!data || !data.semesters) return;

    var P = SNPSU.palette;

    function stackedSplit(id, payload, colors) {
        var total = payload.values.reduce(function (sum, value) { return sum + value; }, 0);
        SNPSU.make(id, {
            type: "bar",
            data: {
                labels: payload.labels,
                datasets: payload.labels.map(function (label, index) {
                    return {
                        label: label,
                        data: [payload.values[index]],
                        backgroundColor: colors[index],
                        borderRadius: 4
                    };
                })
            },
            options: {
                indexAxis: "y",
                plugins: {
                    legend: { position: "bottom" },
                    tooltip: {
                        callbacks: {
                            label: function (ctx) {
                                var share = total ? Math.round((ctx.parsed.x / total) * 100) : 0;
                                return ctx.dataset.label + ": " + ctx.parsed.x + " (" + share + "%)";
                            }
                        }
                    }
                },
                scales: {
                    x: SNPSU.valueAxis({ stacked: true, ticks: { precision: 0 } }),
                    y: SNPSU.categoryAxis({ stacked: true, ticks: { color: P.ink } })
                }
            }
        });
    }

    function rankingChart(id, rows, color) {
        SNPSU.make(id, {
            type: "bar",
            data: {
                labels: rows.map(function (row) { return row.name; }),
                datasets: [{
                    label: "CGPA",
                    data: rows.map(function (row) { return row.cgpa; }),
                    backgroundColor: color,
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
                                return rows[ctx.dataIndex].department;
                            }
                        }
                    }
                },
                scales: {
                    x: SNPSU.valueAxis({ max: 10 }),
                    y: SNPSU.categoryAxis({
                        ticks: { color: P.ink, font: { size: 10.5 } }
                    })
                }
            }
        });
    }

    SNPSU.make("semesterChart", {
        type: "bar",
        data: {
            labels: data.semesters.labels.map(function (s) { return "Sem " + s; }),
            datasets: [
                {
                    type: "bar",
                    label: "Attendance %",
                    data: data.semesters.attendance,
                    backgroundColor: P.primaryFill,
                    borderColor: P.primaryLine,
                    borderWidth: 1,
                    yAxisID: "y1",
                    order: 2
                },
                {
                    type: "line",
                    label: "Average CGPA",
                    data: data.semesters.cgpa,
                    borderColor: P.primary,
                    backgroundColor: P.primary,
                    borderWidth: 2,
                    pointRadius: 3,
                    pointBackgroundColor: "#FFFFFF",
                    pointBorderWidth: 2,
                    yAxisID: "y",
                    order: 1
                }
            ]
        },
        options: {
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: { position: "bottom" },
                tooltip: {
                    callbacks: {
                        label: function (ctx) {
                            var suffix = ctx.dataset.yAxisID === "y1" ? "%" : "";
                            return ctx.dataset.label + ": " + ctx.formattedValue + suffix;
                        }
                    }
                }
            },
            scales: {
                x: SNPSU.categoryAxis(),
                y: SNPSU.valueAxis({
                    position: "left",
                    suggestedMax: 10,
                    title: { display: true, text: "CGPA", color: P.slate, font: { size: 11 } }
                }),
                y1: SNPSU.valueAxis({
                    position: "right",
                    suggestedMax: 100,
                    grid: { drawOnChartArea: false },
                    title: { display: true, text: "Attendance %", color: P.slate, font: { size: 11 } }
                })
            }
        }
    });

    stackedSplit("statusChart", data.status, [P.success, P.low]);
    stackedSplit("eligibilityChart", data.eligibility, [P.success, P.low]);

    SNPSU.make("departmentChart", {
        type: "bar",
        data: {
            labels: data.departments.labels,
            datasets: [{
                label: "Average CGPA",
                data: data.departments.cgpa,
                backgroundColor: P.primary,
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
                            var count = data.departments.counts[ctx.dataIndex];
                            var att = data.departments.attendance[ctx.dataIndex];
                            return "Students: " + count + "  |  Attendance: " + att + "%";
                        }
                    }
                }
            },
            scales: {
                x: SNPSU.valueAxis({ max: 10 }),
                y: SNPSU.categoryAxis({ ticks: { color: P.ink, font: { size: 11 } } })
            }
        }
    });

    SNPSU.make("attendanceChart", {
        type: "bar",
        data: {
            labels: data.attendance_dist.labels,
            datasets: [{
                label: "Students",
                data: data.attendance_dist.values,
                backgroundColor: [P.low, P.average, P.primary, P.success],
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

    SNPSU.make("cohortChart", {
        type: "bar",
        data: {
            labels: data.cohorts.labels,
            datasets: [{
                label: "Students",
                data: data.cohorts.values,
                backgroundColor: [P.high, P.average, P.low],
                borderRadius: 4
            }]
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.categoryAxis(),
                y: SNPSU.valueAxis({ ticks: { precision: 0 } })
            }
        }
    });

    SNPSU.make("departmentCohortChart", {
        type: "bar",
        data: {
            labels: data.department_cohorts.labels,
            datasets: [
                {
                    label: "High (8.5+)",
                    data: data.department_cohorts.high,
                    backgroundColor: P.high,
                    stack: "cohorts"
                },
                {
                    label: "Average (4.0–8.4)",
                    data: data.department_cohorts.average,
                    backgroundColor: P.average,
                    stack: "cohorts"
                },
                {
                    label: "Low (<4.0)",
                    data: data.department_cohorts.low,
                    backgroundColor: P.low,
                    stack: "cohorts"
                }
            ]
        },
        options: {
            indexAxis: "y",
            plugins: {
                legend: { position: "bottom" },
                tooltip: {
                    callbacks: {
                        afterBody: function (items) {
                            if (!items.length) return "";
                            return "Avg CGPA: " + data.department_cohorts.avg_cgpa[items[0].dataIndex];
                        }
                    }
                }
            },
            scales: {
                x: SNPSU.valueAxis({ stacked: true, ticks: { precision: 0 } }),
                y: SNPSU.categoryAxis({ stacked: true, ticks: { color: P.ink } })
            }
        }
    });

    rankingChart("leadersChart", data.leaders, P.success);
    rankingChart("laggardsChart", data.laggards, P.low);

    SNPSU.make("cgpaHistogramChart", {
        type: "bar",
        data: {
            labels: data.cgpa_histogram.labels,
            datasets: [{
                label: "Students",
                data: data.cgpa_histogram.values,
                backgroundColor: P.violet,
                borderRadius: 3,
                maxBarThickness: 24
            }]
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.categoryAxis({
                    ticks: {
                        color: P.slate,
                        maxRotation: 50,
                        minRotation: 35,
                        font: { size: 9.5 }
                    }
                }),
                y: SNPSU.valueAxis({ ticks: { precision: 0 } })
            }
        }
    });
})();
