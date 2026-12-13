/* Data Explorer interactions: contact masking and raw document inspection. */
(function () {
    "use strict";

    var table = document.querySelector(".data-explorer-table");
    var revealButton = document.querySelector("[data-reveal-contact]");
    var panel = document.querySelector("[data-inspect-panel]");
    var backdrop = document.querySelector(".inspect-backdrop");
    var jsonOutput = document.querySelector("[data-inspect-json]");
    var closeControls = document.querySelectorAll("[data-inspect-close]");
    var rows = [];

    try {
        var block = document.getElementById("snpsu-raw-data");
        rows = block ? JSON.parse(block.textContent) : [];
    } catch (err) {
        rows = [];
    }

    function setContactValues(revealed) {
        document.querySelectorAll(".contact-value").forEach(function (node) {
            node.textContent = revealed ? node.getAttribute("data-value") : "••••••••";
            node.classList.toggle("revealed", revealed);
        });
        if (revealButton) {
            revealButton.setAttribute("aria-pressed", revealed ? "true" : "false");
            revealButton.textContent = revealed ? "Hide contact fields" : "Reveal contact fields";
        }
    }

    if (revealButton) {
        revealButton.addEventListener("click", function () {
            setContactValues(revealButton.getAttribute("aria-pressed") !== "true");
        });
    }

    function closePanel() {
        if (!panel) return;
        panel.hidden = true;
        panel.setAttribute("aria-hidden", "true");
        if (backdrop) backdrop.hidden = true;
        document.body.classList.remove("inspect-open");
    }

    function openPanel(index) {
        var record = rows[index];
        if (!panel || !jsonOutput || !record) return;
        jsonOutput.textContent = JSON.stringify(record, null, 2);
        panel.hidden = false;
        panel.setAttribute("aria-hidden", "false");
        if (backdrop) backdrop.hidden = false;
        document.body.classList.add("inspect-open");
        var closeButton = panel.querySelector("[data-inspect-close]");
        if (closeButton) closeButton.focus();
    }

    document.querySelectorAll("[data-inspect]").forEach(function (button) {
        button.addEventListener("click", function () {
            openPanel(Number(button.getAttribute("data-inspect")));
        });
    });

    closeControls.forEach(function (control) {
        control.addEventListener("click", closePanel);
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && panel && !panel.hidden) closePanel();
    });

    document.querySelectorAll("[data-auto-submit]").forEach(function (control) {
        control.addEventListener("change", function () {
            var form = control.closest("form");
            if (form) form.submit();
        });
    });

    if (table) table.setAttribute("aria-rowcount", String(rows.length));
})();
