/* Dashboard charts. Data is rendered by Flask into #snpsu-dashboard-data. */
(function () {
    "use strict";

    if (!window.SNPSU || !SNPSU.ready) return;
    var data = SNPSU.readJson("snpsu-dashboard-data");
    if (!data || !data.semesters) return;

    var P = SNPSU.palette;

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

    SNPSU.make("statusChart", {
        type: "doughnut",
        data: {
            labels: data.status.labels,
            datasets: [{
                data: data.status.values,
                backgroundColor: [P.success, P.danger],
                borderWidth: 0,
                hoverOffset: 4
            }]
        },
        options: {
            cutout: "68%",
            plugins: { legend: { position: "bottom" } }
        }
    });

    SNPSU.make("eligibilityChart", {
        type: "doughnut",
        data: {
            labels: data.eligibility.labels,
            datasets: [{
                data: data.eligibility.values,
                backgroundColor: [P.success, P.danger],
                borderWidth: 0,
                hoverOffset: 4
            }]
        },
        options: {
            cutout: "68%",
            plugins: { legend: { position: "bottom" } }
        }
    });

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
})();
