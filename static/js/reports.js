/* Reports page charts. */
(function () {
    "use strict";

    if (!window.SNPSU || !SNPSU.ready) return;
    var data = SNPSU.readJson("snpsu-reports-data");
    if (!data) return;

    var P = SNPSU.palette;

    SNPSU.make("reportStatusChart", {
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

    SNPSU.make("reportEligibilityChart", {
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
})();
