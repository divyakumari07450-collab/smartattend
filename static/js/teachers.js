// ===== SmartAttend - Teachers page (admin) =====
(function () {
    const box = document.getElementById("pageMessage");
    const card = document.getElementById("resultCard");
    const form = document.getElementById("teacherForm");

    function show(text, type) {
        box.textContent = text;
        box.className = "alert " + type;
        box.hidden = false;
        window.scrollTo({ top: 0, behavior: "smooth" });
    }

    // After the page reloads, show the one-time password (then forget it)
    const saved = sessionStorage.getItem("teacherCred");
    if (saved) {
        sessionStorage.removeItem("teacherCred");
        try {
            const c = JSON.parse(saved);
            document.getElementById("credUser").textContent = c.username;
            document.getElementById("credPass").textContent = c.password;
            card.hidden = false;
        } catch (e) { /* ignore */ }
    }

    form.addEventListener("submit", async function (event) {
        event.preventDefault();
        const name = document.getElementById("tname").value.trim();
        const email = document.getElementById("temail").value.trim();
        if (!name || !email) { show("Please enter the name and email.", "error"); return; }

        const btn = document.getElementById("addBtn");
        btn.disabled = true;
        let data;
        try {
            const response = await fetch("/api/teachers", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ name: name, email: email })
            });
            data = await response.json();
        } catch (e) {
            data = { success: false, message: "Cannot reach the server. Is Flask running?" };
        }

        if (data.success) {
            sessionStorage.setItem("teacherCred",
                JSON.stringify({ username: data.username, password: data.temp_password }));
            window.location.reload();
        } else {
            show(data.message, "error");
            btn.disabled = false;
        }
    });

    document.querySelectorAll(".btn-delete").forEach(function (btn) {
        btn.addEventListener("click", async function () {
            if (!confirm("Delete teacher " + btn.dataset.name + "?\n\nTheir login is removed immediately.")) return;
            btn.disabled = true;
            let data;
            try {
                const response = await fetch("/api/teachers/" + btn.dataset.id, { method: "DELETE" });
                data = await response.json();
            } catch (e) {
                data = { success: false, message: "Cannot reach the server." };
            }
            if (data.success) { window.location.reload(); }
            else { show(data.message, "error"); btn.disabled = false; }
        });
    });
})();
