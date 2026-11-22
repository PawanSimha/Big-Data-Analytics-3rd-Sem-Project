/* Student profile cohort comparison charts. */
(function () {
    "use strict";

    if (!window.SNPSU || !SNPSU.ready) return;
    var data = SNPSU.readJson("snpsu-profile-data");
    if (!data) return;

    var P = SNPSU.palette;
    var labels = ["This student", "Department average", "College average"];

    SNPSU.make("cgpaCompareChart", {
        type: "bar",
        data: {
            labels: labels,
            datasets: [{
                label: "CGPA",
                data: [data.student.cgpa, data.cohort.dept_cgpa, data.cohort.college_cgpa],
                backgroundColor: [P.primary, P.successFill, P.primaryFill],
                borderColor: [P.primary, P.success, P.primary],
                borderWidth: 1,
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

    SNPSU.make("attendanceCompareChart", {
        type: "bar",
        data: {
            labels: labels,
            datasets: [{
                label: "Attendance %",
                data: [data.student.attendance, data.cohort.dept_attendance, data.cohort.college_attendance],
                backgroundColor: [P.primary, P.successFill, P.primaryFill],
                borderColor: [P.primary, P.success, P.primary],
                borderWidth: 1,
                borderRadius: 4
            }]
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                x: SNPSU.categoryAxis({ ticks: { color: P.ink, font: { size: 10.5 } } }),
                y: SNPSU.valueAxis({ max: 100 })
            }
        }
    });
})();
