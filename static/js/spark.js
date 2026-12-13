/* Spark Charts page: live chart rendering, generation status and logs. */
(function () {
    "use strict";

    var statusEl = document.getElementById("sparkStatus");
    var logEl = document.getElementById("sparkLog");
    var liveToggle = document.getElementById("liveToggle");
    var generateButtons = document.querySelectorAll("[data-spark-generate]");
    var csrfMeta = document.querySelector('meta[name="csrf-token"]');
    var csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

    var dataTimer = null;
    var statusTimer = null;
    var logTimer = null;
    var startedAt = 0;

    function setStatus(message, tone) {
        if (!statusEl) return;
        statusEl.textContent = message;
        statusEl.className = "spark-status" + (tone ? " " + tone : "");
    }

    function setBusy(busy) {
        generateButtons.forEach(function (button) {
            button.disabled = busy;
        });
    }

    function render(data) {
        if (!data || !window.SNPSU || !SNPSU.ready) return;
        var P = SNPSU.palette;

        SNPSU.make("sparkDeptChart", {
            type: "bar",
            data: {
                labels: data.departments.labels,
                datasets: [
                    {
                        type: "bar",
                        label: "Students",
                        data: data.departments.counts,
                        backgroundColor: P.primaryFill,
                        borderColor: P.primaryLine,
                        borderWidth: 1,
                        yAxisID: "y1",
                        order: 2
                    },
                    {
                        type: "line",
                        label: "Avg CGPA",
                        data: data.departments.avg_cgpa,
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
                plugins: { legend: { position: "bottom" } },
                scales: {
                    x: SNPSU.categoryAxis(),
                    y: SNPSU.valueAxis({ suggestedMax: 10 }),
                    y1: SNPSU.valueAxis({
                        position: "right",
                        grid: { drawOnChartArea: false }
                    })
                }
            }
        });

        SNPSU.make("sparkStatusChart", {
            type: "bar",
            data: {
                labels: data.status.labels,
                datasets: [{
                    label: "Students",
                    data: data.status.counts,
                    backgroundColor: [P.success, P.low],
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

        SNPSU.make("sparkEligibilityChart", {
            type: "bar",
            data: {
                labels: data.eligibility.labels,
                datasets: [{
                    label: "Students",
                    data: data.eligibility.counts,
                    backgroundColor: [P.success, P.low],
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

        SNPSU.make("sparkSemesterChart", {
            type: "line",
            data: {
                labels: data.semester.semesters.map(function (item) {
                    return "Sem " + item;
                }),
                datasets: [
                    {
                        label: "Avg CGPA",
                        data: data.semester.avg_cgpa,
                        borderColor: P.primary,
                        backgroundColor: P.primary,
                        borderWidth: 2,
                        pointRadius: 3,
                        yAxisID: "y"
                    },
                    {
                        label: "Attendance %",
                        data: data.semester.avg_attendance,
                        borderColor: P.success,
                        backgroundColor: "transparent",
                        borderWidth: 2,
                        borderDash: [5, 4],
                        pointRadius: 3,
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
                        grid: { drawOnChartArea: false }
                    })
                }
            }
        });

        SNPSU.make("sparkScatterChart", {
            type: "scatter",
            data: {
                datasets: [{
                    label: "Students",
                    data: data.scatter.map(function (point) {
                        return {
                            x: point.attendance,
                            y: point.cgpa,
                            name: point.name,
                            department: point.department,
                            status: point.status
                        };
                    }),
                    pointRadius: 4,
                    backgroundColor: data.scatter.map(function (point) {
                        return point.status === "Inactive" ? P.dangerFill : P.successFill;
                    }),
                    borderColor: data.scatter.map(function (point) {
                        return point.status === "Inactive" ? P.danger : P.success;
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
                                var point = ctx.raw;
                                return point.name + " — CGPA " + point.y.toFixed(2) +
                                    ", attendance " + point.x.toFixed(1) + "%";
                            },
                            afterLabel: function (ctx) {
                                return ctx.raw.department + " · " + ctx.raw.status;
                            }
                        }
                    }
                },
                scales: {
                    x: SNPSU.valueAxis({
                        min: 0,
                        max: 100,
                        title: { display: true, text: "Attendance %", font: { size: 11 } }
                    }),
                    y: SNPSU.valueAxis({
                        min: 0,
                        max: 10,
                        title: { display: true, text: "CGPA", font: { size: 11 } }
                    })
                }
            }
        });
    }

    function fetchData() {
        fetch("/spark-charts/data")
            .then(function (response) { return response.json(); })
            .then(function (result) {
                if (!result.ok) {
                    setStatus("No database data is available for live charts.", "warning");
                    return;
                }
                render(result.data);
            })
            .catch(function () {
                setStatus("Live chart data could not be loaded.", "danger");
            });
    }

    function fetchLogs() {
        fetch("/spark-charts/logs?n=200")
            .then(function (response) { return response.json(); })
            .then(function (result) {
                if (!logEl) return;
                logEl.textContent = result.logs || "No recent generation activity.";
                logEl.scrollTop = logEl.scrollHeight;
            })
            .catch(function () {
                if (logEl) logEl.textContent = "Log output is unavailable.";
            });
    }

    function stopPolling() {
        if (statusTimer) clearInterval(statusTimer);
        if (logTimer) clearInterval(logTimer);
        statusTimer = null;
        logTimer = null;
    }

    function checkStatus() {
        fetch("/spark-charts/status")
            .then(function (response) { return response.json(); })
            .then(function (result) {
                if (result.count > 0 && result.latest && result.latest >= startedAt) {
                    stopPolling();
                    setStatus("Charts generated. Refreshing the page…", "success");
                    setTimeout(function () { window.location.reload(); }, 1200);
                }
            })
            .catch(function () {
                stopPolling();
                setBusy(false);
                setStatus("Status could not be checked. See the run log for details.", "danger");
            });
    }

    function startGeneration(mode) {
        setBusy(true);
        startedAt = Math.floor(Date.now() / 1000);
        setStatus(mode === "fast" ? "Quick generation started…" : "Full Spark generation started…", "info");
        if (logEl) logEl.textContent = "Starting generation…";

        fetch("/spark-charts/generate", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken
            },
            body: JSON.stringify({ mode: mode })
        })
            .then(function (response) {
                if (!response.ok) throw new Error("start failed");
                statusTimer = setInterval(checkStatus, 3000);
                logTimer = setInterval(fetchLogs, 2000);
            })
            .catch(function () {
                setBusy(false);
                setStatus("Generation could not be started. See the run log for details.", "danger");
            });
    }

    generateButtons.forEach(function (button) {
        button.addEventListener("click", function () {
            startGeneration(button.getAttribute("data-spark-generate"));
        });
    });

    if (liveToggle) {
        liveToggle.addEventListener("change", function () {
            if (dataTimer) clearInterval(dataTimer);
            dataTimer = liveToggle.checked ? setInterval(fetchData, 5000) : null;
        });
    }

    fetchData();
    fetchLogs();
})();
