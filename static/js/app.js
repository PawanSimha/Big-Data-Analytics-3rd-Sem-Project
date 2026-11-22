/* Global application behaviour: navigation drawer, flash messages, confirmations. */
(function () {
    "use strict";

    var body = document.body;
    var toggle = document.querySelector("[data-nav-toggle]");
    var closeControls = document.querySelectorAll("[data-nav-close]");

    function setNav(open) {
        body.classList.toggle("nav-open", open);
        if (toggle) {
            toggle.setAttribute("aria-expanded", open ? "true" : "false");
        }
    }

    if (toggle) {
        toggle.addEventListener("click", function () {
            setNav(!body.classList.contains("nav-open"));
        });
    }

    closeControls.forEach(function (control) {
        control.addEventListener("click", function () {
            setNav(false);
            if (toggle) toggle.focus();
        });
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && body.classList.contains("nav-open")) {
            setNav(false);
            if (toggle) toggle.focus();
        }
    });

    window.addEventListener("resize", function () {
        if (window.innerWidth > 1024) setNav(false);
    });

    // Dismissible flash messages.
    document.querySelectorAll("[data-dismiss]").forEach(function (button) {
        button.addEventListener("click", function () {
            var alert = button.closest(".alert");
            if (alert) alert.remove();
        });
    });

    // Destructive actions ask for confirmation.
    document.querySelectorAll("[data-confirm]").forEach(function (form) {
        form.addEventListener("submit", function (event) {
            var message = form.getAttribute("data-confirm") || "Are you sure?";
            if (!window.confirm(message)) {
                event.preventDefault();
            }
        });
    });

    // Mark the current date in the top bar without depending on the server clock.
    var dateEl = document.querySelector("[data-current-date]");
    if (dateEl) {
        try {
            dateEl.textContent = new Date().toLocaleDateString(undefined, {
                day: "2-digit",
                month: "short",
                year: "numeric"
            });
        } catch (err) {
            /* keep the server-rendered value */
        }
    }
})();
