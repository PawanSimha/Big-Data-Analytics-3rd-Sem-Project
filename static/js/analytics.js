/* Analytics page charts. */
(function () {
    "use strict";

    if (!window.SNPSU || !SNPSU.ready) return;
    var data = SNPSU.readJson("snpsu-analytics-data");
    if (!data) return;

    var P = SNPSU.palette;

    SNPSU.make("cgpaDistChart", {
        type: "bar",
        data: {
            labels: data.cgpa_dist.labels,
            datasets: [{
                label: "Students",
                data: data.cgpa_dist.values,
                backgroundColor: data.cgpa_dist.labels.map(function (label) {
                    if (label.indexOf("Below") === 0) return P.danger;
                    if (label.indexOf("4") === 0 || label.indexOf("5") === 0) return P.warning;
                    if (label.indexOf("8") === 0 || label.indexOf("9") === 0) return P.success;
                    return P.primary;
                }),
                borderRadius: 4
            }]
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.categoryAxis({ ticks: { color: P.ink, font: { size: 10.5 } } }),
                y: SNPSU.valueAxis({ ticks: { precision: 0 } })
            }
        }
    });

    SNPSU.make("deptCompareChart", {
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
                            return "Students: " + data.departments.counts[ctx.dataIndex];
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

    SNPSU.make("scatterChart", {
        type: "scatter",
        data: {
            datasets: [{
                label: "Students",
                data: data.scatter.map(function (p) {
                    return { x: p.attendance, y: p.cgpa, name: p.name, dept: p.department, status: p.status };
                }),
                pointRadius: 5,
                pointHoverRadius: 7,
                backgroundColor: data.scatter.map(function (p) {
                    return p.status === "Inactive" ? P.dangerFill : P.successFill;
                }),
                borderColor: data.scatter.map(function (p) {
                    return p.status === "Inactive" ? P.danger : P.success;
                }),
                borderWidth: 1.5
            }]
        },
        options: {
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: function (ctx) {
                            var p = ctx.raw;
                            return p.name + " — CGPA " + p.y.toFixed(2) + ", attendance " + p.x.toFixed(1) + "%";
                        },
                        afterLabel: function (ctx) {
                            return ctx.raw.dept + " · " + ctx.raw.status;
                        }
                    }
                }
            },
            scales: {
                x: SNPSU.valueAxis({
                    min: 0,
                    max: 100,
                    title: { display: true, text: "Attendance %", color: P.slate, font: { size: 11 } }
                }),
                y: SNPSU.valueAxis({
                    min: 0,
                    max: 10,
                    title: { display: true, text: "CGPA", color: P.slate, font: { size: 11 } }
                })
            }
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

    SNPSU.make("semesterTrendChart", {
        type: "line",
        data: {
            labels: data.semesters.labels.map(function (s) { return "Sem " + s; }),
            datasets: [
                {
                    label: "Average CGPA",
                    data: data.semesters.cgpa,
                    borderColor: P.primary,
                    backgroundColor: P.primaryFill,
                    fill: true,
                    borderWidth: 2,
                    pointRadius: 3,
                    pointBackgroundColor: "#FFFFFF",
                    pointBorderWidth: 2
                },
                {
                    label: "Average attendance %",
                    data: data.semesters.attendance,
                    borderColor: P.success,
                    backgroundColor: "transparent",
                    borderWidth: 2,
                    borderDash: [5, 4],
                    pointRadius: 3,
                    pointBackgroundColor: "#FFFFFF",
                    pointBorderWidth: 2,
                    yAxisID: "y1"
                }
            ]
        },
        options: {
            interaction: { mode: "index", intersect: false },
            plugins: { legend: { position: "bottom" } },
            scales: {
                x: SNPSU.categoryAxis(),
                y: SNPSU.valueAxis({ suggestedMax: 10 }),
                y1: SNPSU.valueAxis({
                    position: "right",
                    suggestedMax: 100,
                    grid: { drawOnChartArea: false }
                })
            }
        }
    });
})();
