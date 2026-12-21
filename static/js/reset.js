// ===== SmartAttend - Admin password reset buttons =====
(function () {
    const box = document.getElementById("pageMessage");

    document.querySelectorAll(".btn-reset").forEach(function (btn) {
        btn.addEventListener("click", async function () {
            const name = btn.dataset.name;
            if (!confirm("Reset the password of " + name + "?\n\nThe old password stops working at once. " +
                         "A new temporary password will be shown once.")) return;

            btn.disabled = true;
            let data;
            try {
                const response = await fetch("/api/users/reset-password", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ kind: btn.dataset.kind, id: Number(btn.dataset.id) })
                });
                data = await response.json();
            } catch (e) {
                data = { success: false, message: "Cannot reach the server. Is Flask running?" };
            }

            if (data.success) {
                box.textContent = "New temporary password for " + name + " (username: " + data.username +
                    "):  " + data.temp_password + "   Write it down now. It is shown only once, " +
                    "and " + name + " must change it at the next login.";
                box.className = "alert success";
            } else {
                box.textContent = data.message;
                box.className = "alert error";
            }
            box.hidden = false;
            window.scrollTo({ top: 0, behavior: "smooth" });
            btn.disabled = false;
        });
    });
})();
