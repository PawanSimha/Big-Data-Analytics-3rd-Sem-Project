/* Shared Chart.js helpers and design tokens. */
(function () {
    "use strict";

    if (typeof Chart === "undefined") {
        window.SNPSU = { ready: false };
        return;
    }

    var palette = {
        primary: "#2563EB",
        primaryFill: "rgba(37, 99, 235, 0.14)",
        primaryLine: "rgba(37, 99, 235, 0.45)",
        success: "#16A34A",
        successFill: "rgba(22, 163, 74, 0.16)",
        warning: "#D97706",
        warningFill: "rgba(217, 119, 6, 0.16)",
        danger: "#DC2626",
        dangerFill: "rgba(220, 38, 38, 0.16)",
        slate: "#64748B",
        grid: "#EEF2F7",
        border: "#E2E8F0",
        ink: "#172033",
        high: "#2563EB",
        average: "#D97706",
        low: "#B42318",
        violet: "#7C3AED"
    };

    Chart.defaults.font.family = 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif';
    Chart.defaults.font.size = 12;
    Chart.defaults.color = palette.slate;
    Chart.defaults.borderColor = palette.border;
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 7;
    Chart.defaults.plugins.legend.labels.boxHeight = 7;
    Chart.defaults.plugins.legend.labels.padding = 16;
    Chart.defaults.plugins.tooltip.backgroundColor = "#0F172A";
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    Chart.defaults.plugins.tooltip.titleFont = { weight: "600", size: 12 };
    Chart.defaults.plugins.tooltip.bodyFont = { size: 12 };
    Chart.defaults.plugins.tooltip.displayColors = true;
    Chart.defaults.plugins.tooltip.boxPadding = 4;
    Chart.defaults.elements.bar.borderRadius = 5;
    Chart.defaults.elements.bar.maxBarThickness = 38;
    Chart.defaults.elements.line.tension = 0.3;
    Chart.defaults.elements.point.hoverRadius = 5;

    function valueAxis(extra) {
        var base = {
            beginAtZero: true,
            grid: { color: palette.grid, drawBorder: false },
            border: { display: false },
            ticks: { color: palette.slate, padding: 6, maxTicksLimit: 6 }
        };
        return Object.assign(base, extra || {});
    }

    function categoryAxis(extra) {
        var base = {
            grid: { display: false },
            border: { display: false },
            ticks: { color: palette.slate, padding: 6, autoSkip: false, maxRotation: 0 }
        };
        return Object.assign(base, extra || {});
    }

    function make(id, config) {
        var canvas = document.getElementById(id);
        if (!canvas) return null;
        var existing = Chart.getChart(canvas);
        if (existing) existing.destroy();
        return new Chart(canvas, config);
    }

    function readJson(id) {
        var node = document.getElementById(id);
        if (!node) return null;
        try {
            return JSON.parse(node.textContent || "null");
        } catch (err) {
            return null;
        }
    }

    function plotlyLayout(extra) {
        return Object.assign({
            paper_bgcolor: "rgba(0,0,0,0)",
            plot_bgcolor: "rgba(0,0,0,0)",
            font: {
                family: Chart.defaults.font.family,
                size: 12,
                color: palette.slate
            },
            margin: { l: 55, r: 20, t: 30, b: 55 },
            legend: { orientation: "h", y: 1.12, x: 0 },
            hovermode: "closest",
            autosize: true
        }, extra || {});
    }

    window.SNPSU = {
        ready: true,
        palette: palette,
        valueAxis: valueAxis,
        categoryAxis: categoryAxis,
        make: make,
        readJson: readJson,
        plotlyLayout: plotlyLayout,
        plotlyConfig: { responsive: true, displaylogo: false, displayModeBar: false }
    };
})();
