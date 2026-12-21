// ===== SmartAttend - Account page =====
(function () {
    const msg = document.getElementById("msg");
    const form = document.getElementById("pwForm");

    function show(text, type) {
        msg.textContent = text;
        msg.className = "alert " + type;
        msg.hidden = false;
        window.scrollTo({ top: 0, behavior: "smooth" });
    }

    async function postJSON(url, body) {
        const response = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body)
        });
        try { return await response.json(); }
        catch (e) { return { success: false, message: "Server error. Check the Flask terminal." }; }
    }

    const saved = sessionStorage.getItem("acctMsg");
    if (saved) { sessionStorage.removeItem("acctMsg"); show(saved, "success"); }

    // Change password
    form.addEventListener("submit", async function (event) {
        event.preventDefault();
        const current = document.getElementById("current").value;
        const next = document.getElementById("new").value;
        const confirmPw = document.getElementById("confirm").value;
        if (!current || !next || !confirmPw) { show("Please fill in all three fields.", "error"); return; }

        const btn = document.getElementById("pwBtn");
        btn.disabled = true;
        let data;
        try {
            data = await postJSON("/api/change-password",
                { current_password: current, new_password: next, confirm_password: confirmPw });
        } catch (e) { data = { success: false, message: "Cannot reach the server. Is Flask running?" }; }

        if (data.success) {
            show(data.message, "success");
            form.reset();
            if (form.dataset.forced === "yes") {
                setTimeout(function () { window.location.href = "/login"; }, 1200);
                return;
            }
        } else {
            show(data.message, "error");
        }
        btn.disabled = false;
    });

    // Student privacy buttons
    const TEXT = {
        delete_face: "Delete your facial data?\n\nYou will need to register your face again to use face attendance.",
        withdraw: "Withdraw your consent?\n\nThis also deletes your facial data. Only the admin can record consent again."
    };
    document.querySelectorAll("#privacyPanel [data-action]").forEach(function (btn) {
        btn.addEventListener("click", async function () {
            const action = btn.dataset.action;
            if (!confirm(TEXT[action])) return;
            btn.disabled = true;
            let data;
            try { data = await postJSON("/api/me/privacy", { action: action }); }
            catch (e) { data = { success: false, message: "Cannot reach the server." }; }
            if (data.success) {
                sessionStorage.setItem("acctMsg", data.message);
                window.location.reload();
            } else {
                show(data.message, "error");
                btn.disabled = false;
            }
        });
    });
})();
