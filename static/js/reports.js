/* Reports page charts. */
(function () {
    "use strict";

    if (!window.SNPSU || !SNPSU.ready) return;
    var data = SNPSU.readJson("snpsu-reports-data");
    if (!data) return;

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

    stackedSplit("reportStatusChart", data.status, [P.success, P.low]);
    stackedSplit("reportEligibilityChart", data.eligibility, [P.success, P.low]);

    SNPSU.make("reportDeptChart", {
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
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.categoryAxis({ ticks: { color: P.ink, font: { size: 10.5 } } }),
                y: SNPSU.valueAxis({ max: 10 })
            }
        }
    });

    SNPSU.make("reportCohortChart", {
        type: "bar",
        data: {
            labels: data.department_cohorts.labels,
            datasets: [
                {
                    label: "High",
                    data: data.department_cohorts.high,
                    backgroundColor: P.high,
                    stack: "cohorts"
                },
                {
                    label: "Average",
                    data: data.department_cohorts.average,
                    backgroundColor: P.average,
                    stack: "cohorts"
                },
                {
                    label: "Low",
                    data: data.department_cohorts.low,
                    backgroundColor: P.low,
                    stack: "cohorts"
                }
            ]
        },
        options: {
            indexAxis: "y",
            plugins: { legend: { position: "bottom" } },
            scales: {
                x: SNPSU.valueAxis({ stacked: true, ticks: { precision: 0 } }),
                y: SNPSU.categoryAxis({ stacked: true, ticks: { color: P.ink } })
            }
        }
    });
})();
