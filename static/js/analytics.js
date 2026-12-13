/* Analytics page charts. */
(function () {
    "use strict";

    if (!window.SNPSU || !SNPSU.ready) return;
    var data = SNPSU.readJson("snpsu-analytics-data");
    if (!data) return;

    var P = SNPSU.palette;
    var seriesColors = [P.high, P.violet, P.average, P.primary, P.success, P.slate, P.low];

    SNPSU.make("cgpaDistChart", {
        type: "bar",
        data: {
            labels: data.cgpa_dist.labels,
            datasets: [{
                label: "Students",
                data: data.cgpa_dist.values,
                backgroundColor: [P.low, P.average, P.primary, P.success],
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

    SNPSU.make("cgpaHistogramChart", {
        type: "bar",
        data: {
            labels: data.cgpa_histogram.labels,
            datasets: [{
                label: "Students",
                data: data.cgpa_histogram.values,
                backgroundColor: P.violet,
                borderRadius: 3,
                maxBarThickness: 26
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

    SNPSU.make("cohortMixChart", {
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
            indexAxis: "y",
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.valueAxis({ ticks: { precision: 0 } }),
                y: SNPSU.categoryAxis({ ticks: { color: P.ink } })
            }
        }
    });

    SNPSU.make("scatterChart", {
        type: "scatter",
        data: {
            datasets: [{
                label: "Students",
                data: data.scatter.map(function (p) {
                    return {
                        x: p.attendance,
                        y: p.cgpa,
                        name: p.name,
                        dept: p.department,
                        status: p.status
                    };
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

    var eligibilityTotal = data.eligibility.values.reduce(function (sum, value) { return sum + value; }, 0);
    SNPSU.make("eligibilityChart", {
        type: "bar",
        data: {
            labels: data.eligibility.labels,
            datasets: data.eligibility.labels.map(function (label, index) {
                return {
                    label: label,
                    data: [data.eligibility.values[index]],
                    backgroundColor: index === 0 ? P.success : P.low,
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
                            var share = eligibilityTotal
                                ? Math.round((ctx.parsed.x / eligibilityTotal) * 100) : 0;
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

    if (typeof Plotly === "undefined" || !data.plotly) return;
    var plot = data.plotly;

    function violinTraces(values, metric) {
        return plot.departments.map(function (department, index) {
            var color = seriesColors[index % seriesColors.length];
            var trace = {
                type: "violin",
                name: department,
                y: values[index],
                box: { visible: true },
                meanline: { visible: true },
                points: false,
                spanmode: "hard",
                line: { color: color, width: 1 },
                fillcolor: color + "44"
            };
            if (metric === "attendance") trace.x = values[index].map(function () { return department; });
            return trace;
        });
    }

    Plotly.newPlot("violinCgpaChart", violinTraces(plot.cgpa_by_department, "cgpa"),
        SNPSU.plotlyLayout({
            showlegend: false,
            yaxis: { title: { text: "CGPA" }, range: [0, 10], gridcolor: P.grid, zeroline: false }
        }), SNPSU.plotlyConfig);

    Plotly.newPlot("violinAttendanceChart", violinTraces(plot.attendance_by_department, "attendance"),
        SNPSU.plotlyLayout({
            showlegend: false,
            yaxis: { title: { text: "Attendance %" }, range: [0, 100], gridcolor: P.grid, zeroline: false }
        }), SNPSU.plotlyConfig);

    Plotly.newPlot("boxCohortChart", plot.cohorts.map(function (cohort, index) {
        var values = plot.cgpa_by_cohort[index];
        return {
            type: "box",
            name: cohort,
            x: values.map(function () { return cohort; }),
            y: values,
            boxmean: true,
            marker: { color: [P.low, P.average, P.high][index] },
            fillcolor: [P.low, P.average, P.high][index] + "33"
        };
    }), SNPSU.plotlyLayout({
        showlegend: false,
        yaxis: { title: { text: "CGPA" }, range: [0, 10], gridcolor: P.grid, zeroline: false }
    }), SNPSU.plotlyConfig);

    Plotly.newPlot("heatmapChart", [{
        type: "heatmap",
        x: plot.semesters.map(function (semester) { return "Sem " + semester; }),
        y: plot.departments,
        z: plot.heatmap_cgpa,
        colorscale: [
            [0, "#EFF6FF"],
            [0.5, "#93C5FD"],
            [1, "#1D4ED8"]
        ],
        colorbar: { title: { text: "CGPA" } },
        hovertemplate: "%{y} · %{x}<br>Average CGPA: %{z:.2f}<extra></extra>"
    }], SNPSU.plotlyLayout({
        yaxis: { autorange: "reversed" },
        xaxis: { title: { text: "Semester" } },
        margin: { l: 95, r: 20, t: 20, b: 55 }
    }), SNPSU.plotlyConfig);
})();
