/* Add/edit student form: live percentage and status preview. */
(function () {
    "use strict";

    var cgpaInput = document.getElementById("cgpa");
    var attendanceInput = document.getElementById("attendance");
    var percentageOutput = document.getElementById("percentagePreview");
    var statusOutput = document.getElementById("statusPreview");
    var eligibilityOutput = document.getElementById("eligibilityPreview");

    var passCgpa = parseFloat(document.body.getAttribute("data-pass-cgpa")) || 4.0;
    var minAttendance = parseFloat(document.body.getAttribute("data-min-attendance")) || 25.0;

    function update() {
        var cgpa = parseFloat(cgpaInput && cgpaInput.value);
        var attendance = parseFloat(attendanceInput && attendanceInput.value);

        if (percentageOutput) {
            percentageOutput.textContent = isNaN(cgpa) ? "—" : (cgpa * 9.5).toFixed(2) + "%";
        }
        if (statusOutput) {
            if (isNaN(attendance)) {
                statusOutput.textContent = "Enter attendance";
                statusOutput.className = "badge badge-neutral";
            } else {
                var active = attendance >= minAttendance;
                statusOutput.textContent = active ? "Active" : "Inactive";
                statusOutput.className = "badge " + (active ? "badge-success" : "badge-danger");
            }
        }
        if (eligibilityOutput) {
            if (isNaN(cgpa)) {
                eligibilityOutput.textContent = "Enter CGPA";
                eligibilityOutput.className = "badge badge-neutral";
            } else {
                var eligible = cgpa >= passCgpa;
                eligibilityOutput.textContent = eligible ? "Eligible" : "Not Eligible";
                eligibilityOutput.className = "badge " + (eligible ? "badge-success" : "badge-danger");
            }
        }
    }

    if (cgpaInput) cgpaInput.addEventListener("input", update);
    if (attendanceInput) attendanceInput.addEventListener("input", update);
    update();
})();
