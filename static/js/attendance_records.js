// ===== SmartAttend - Attendance records filters =====
(function () {
    const search = document.getElementById("searchInput");
    const statusFilter = document.getElementById("statusFilter");
    const branchFilter = document.getElementById("branchFilter");
    const noMatch = document.getElementById("noMatch");
    if (!search) return;

    function apply() {
        const text = search.value.trim().toLowerCase();
        const status = statusFilter.value;
        const branch = branchFilter.value;
        let visible = 0;

        document.querySelectorAll("#recordsTable tbody tr").forEach(function (row) {
            const show = row.dataset.search.includes(text) &&
                         (!status || row.dataset.status === status) &&
                         (!branch || row.dataset.branch === branch);
            row.hidden = !show;
            if (show) visible++;
        });
        noMatch.hidden = visible !== 0;
    }

    search.addEventListener("input", apply);
    statusFilter.addEventListener("change", apply);
    branchFilter.addEventListener("change", apply);
})();
