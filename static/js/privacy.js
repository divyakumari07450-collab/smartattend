// ===== SmartAttend - Privacy and Consent page (admin) =====
(function () {
    const box = document.getElementById("pageMessage");

    function show(text, type) {
        box.textContent = text;
        box.className = "alert " + type;
        box.hidden = false;
        window.scrollTo({ top: 0, behavior: "smooth" });
    }

    const saved = sessionStorage.getItem("privacyMsg");
    if (saved) { sessionStorage.removeItem("privacyMsg"); show(saved, "success"); }

    const TEXT = {
        delete_face: function (n) { return "Delete the facial data of " + n + "?\n\nTheir face must be registered again before face attendance works."; },
        withdraw: function (n) { return "Withdraw consent for " + n + "?\n\nThis also deletes their facial data. Attendance records are kept."; },
        grant: function (n) { return "Record that " + n + " has given consent for facial data?\n\nOnly do this if the student has agreed in person."; }
    };

    document.querySelectorAll("[data-action]").forEach(function (btn) {
        btn.addEventListener("click", async function () {
            const action = btn.dataset.action;
            if (!confirm(TEXT[action](btn.dataset.name))) return;

            btn.disabled = true;
            let data;
            try {
                const response = await fetch("/api/students/" + btn.dataset.id + "/privacy", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ action: action })
                });
                data = await response.json();
            } catch (e) {
                data = { success: false, message: "Cannot reach the server. Is Flask running?" };
            }

            if (data.success) {
                sessionStorage.setItem("privacyMsg", btn.dataset.name + ": " + data.message);
                window.location.reload();
            } else {
                show(data.message, "error");
                btn.disabled = false;
            }
        });
    });
})();
