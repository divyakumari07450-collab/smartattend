// ===== SmartAttend - Reports page (Chart.js) =====
(function () {
    // ----- search box (works even if charts fail) -----
    const search = document.getElementById("searchInput");
    const noMatch = document.getElementById("noMatch");
    if (search) {
        search.addEventListener("input", function () {
            const text = search.value.trim().toLowerCase();
            let visible = 0;
            document.querySelectorAll("#reportTable tbody tr").forEach(function (row) {
                const show = row.dataset.search.includes(text);
                row.hidden = !show;
                if (show) visible++;
            });
            noMatch.hidden = visible !== 0;
        });
    }

    // ----- charts -----
    const dataEl = document.getElementById("reportData");
    if (!dataEl) return;
    if (typeof Chart === "undefined") {
        document.getElementById("chartError").hidden = false;
        return;
    }

    const d = JSON.parse(dataEl.textContent);
    const BLUE = "#2563eb", PURPLE = "#7c3aed", GREEN = "#16a34a", RED = "#dc2626";
    Chart.defaults.font.family = "Poppins, sans-serif";

    // Show the chart, or a friendly note when there is no data
    function hasData(id, yes) {
        document.getElementById(id).hidden = !yes;
        document.getElementById(id + "-empty").hidden = yes;
        return yes;
    }

    const percentLabel = function (ctx) {
        const v = ctx.parsed.y !== undefined && ctx.chart.options.indexAxis !== "y" ? ctx.parsed.y : ctx.parsed.x;
        return " " + ctx.dataset.label + ": " + v + "%";
    };

    // 1. Today: present vs absent (pie)
    if (hasData("todayChart", d.today.eligible > 0)) {
        new Chart(document.getElementById("todayChart"), {
            type: "pie",
            data: {
                labels: ["Present", "Absent"],
                datasets: [{ data: [d.today.present, d.today.absent], backgroundColor: [GREEN, RED] }]
            },
            options: { maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } }
        });
    }

    // 2. Students at or above the limit (pie)
    if (hasData("riskChart", d.ok_count + d.at_risk > 0)) {
        new Chart(document.getElementById("riskChart"), {
            type: "pie",
            data: {
                labels: ["At or above " + d.low_limit + "%", "Below " + d.low_limit + "%"],
                datasets: [{ data: [d.ok_count, d.at_risk], backgroundColor: [BLUE, RED] }]
            },
            options: { maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } }
        });
    }

    // 3. Every student's percentage (horizontal bars)
    const people = d.students.filter(function (s) { return s.percent !== null; });
    if (hasData("studentChart", people.length > 0)) {
        document.getElementById("studentChartBox").style.height =
            Math.max(300, people.length * 30 + 60) + "px";
        new Chart(document.getElementById("studentChart"), {
            type: "bar",
            data: {
                labels: people.map(function (s) { return s.name + " (" + s.roll_number + ")"; }),
                datasets: [{
                    label: "Attendance",
                    data: people.map(function (s) { return s.percent; }),
                    backgroundColor: people.map(function (s) { return s.percent < d.low_limit ? RED : BLUE; })
                }]
            },
            options: {
                indexAxis: "y", maintainAspectRatio: false,
                scales: { x: { min: 0, max: 100, title: { display: true, text: "Percent" } } },
                plugins: { legend: { display: false }, tooltip: { callbacks: { label: percentLabel } } }
            }
        });
    }

    // 4. Daily present vs absent for the chosen month (stacked bars)
    if (hasData("dailyChart", d.daily.length > 0)) {
        new Chart(document.getElementById("dailyChart"), {
            type: "bar",
            data: {
                labels: d.daily.map(function (x) { return x.label; }),
                datasets: [
                    { label: "Present", data: d.daily.map(function (x) { return x.present; }), backgroundColor: GREEN },
                    { label: "Absent", data: d.daily.map(function (x) { return x.absent; }), backgroundColor: RED }
                ]
            },
            options: {
                maintainAspectRatio: false,
                scales: {
                    x: { stacked: true },
                    y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: "Students" } }
                },
                plugins: { legend: { position: "bottom" } }
            }
        });
    }

    // 5. Monthly percentage, last 6 months (bars)
    if (hasData("monthlyChart", d.monthly.some(function (m) { return m.percent !== null; }))) {
        new Chart(document.getElementById("monthlyChart"), {
            type: "bar",
            data: {
                labels: d.monthly.map(function (m) { return m.label; }),
                datasets: [{
                    label: "Attendance",
                    data: d.monthly.map(function (m) { return m.percent; }),
                    backgroundColor: PURPLE
                }]
            },
            options: {
                maintainAspectRatio: false,
                scales: { y: { min: 0, max: 100, title: { display: true, text: "Percent" } } },
                plugins: { legend: { display: false }, tooltip: { callbacks: { label: percentLabel } } }
            }
        });
    }
})();
