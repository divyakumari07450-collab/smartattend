// ===== SmartAttend - Students list page =====

const searchInput = document.getElementById("searchInput");
const pageMessage = document.getElementById("pageMessage");
const noMatch = document.getElementById("noMatch");

function showPageMessage(text, type) {
    pageMessage.textContent = text;
    pageMessage.className = "alert " + type;
    pageMessage.hidden = false;
}

// 1. Search: hide rows that do not match
if (searchInput) {
    searchInput.addEventListener("input", function () {
        const text = searchInput.value.trim().toLowerCase();
        const rows = document.querySelectorAll("#studentsTable tbody tr");
        let visible = 0;

        rows.forEach(function (row) {
            const match = row.dataset.search.includes(text);
            row.hidden = !match;
            if (match) visible++;
        });

        noMatch.hidden = visible !== 0;
    });
}

// 2. Delete a student
document.querySelectorAll(".btn-delete").forEach(function (button) {
    button.addEventListener("click", async function () {
        const id = button.dataset.id;
        const name = button.dataset.name;

        const sure = confirm(
            "Delete " + name + "?\n\nThis permanently removes the student, " +
            "their login account, face data and attendance records."
        );
        if (!sure) return;

        button.disabled = true;

        try {
            const response = await fetch("/api/students/" + id, { method: "DELETE" });
            const data = await response.json();

            if (data.success) {
                window.location.reload();
            } else {
                showPageMessage(data.message, "error");
                button.disabled = false;
            }
        } catch (error) {
            showPageMessage("Cannot reach the server. Make sure Flask is running.", "error");
            button.disabled = false;
        }
    });
});
