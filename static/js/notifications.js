// ===== SmartAttend - Notifications page =====
(function () {
    const panel = document.getElementById("sendPanel");
    const pageMessage = document.getElementById("pageMessage");
    if (!panel) return;

    function showMessage(text, type) {
        pageMessage.textContent = text;
        pageMessage.className = "alert " + type;
        pageMessage.hidden = false;
        window.scrollTo({ top: 0, behavior: "smooth" });
    }

    // Show the result that was saved just before the page reloaded
    const saved = sessionStorage.getItem("notifyResult");
    if (saved) {
        sessionStorage.removeItem("notifyResult");
        try {
            const m = JSON.parse(saved);
            showMessage(m.text, m.type);
        } catch (e) { /* ignore */ }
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

    function describe(label, c) {
        const parts = [];
        if (c.sent) parts.push(c.sent + " sent");
        if (c.simulated) parts.push(c.simulated + " simulated");
        if (c.failed) parts.push(c.failed + " failed");
        if (c.skipped) parts.push(c.skipped + " skipped (already done)");
        if (c.not_tried) parts.push(c.not_tried + " not tried (stopped after an earlier failure)");
        return label + ": " + (parts.length ? parts.join(", ") : "nothing to do");
    }

    // Send buttons
    panel.querySelectorAll("[data-channels]").forEach(function (button) {
        button.addEventListener("click", async function () {
            const channels = button.dataset.channels.split(",");
            const count = panel.dataset.count;
            const live = channels.some(function (c) {
                return (c === "email" ? panel.dataset.emailLive : panel.dataset.smsLive) === "yes";
            });

            const sure = confirm(
                "Notify " + count + " absent student(s) for " + panel.dataset.label + "?\n\n" +
                (live ? "LIVE mode: real messages will be sent."
                      : "DEMO mode: messages will only be simulated and logged.")
            );
            if (!sure) return;

            panel.querySelectorAll("button").forEach(function (b) { b.disabled = true; });
            button.textContent = "Working...";

            let data;
            try {
                data = await postJSON("/api/notifications/send",
                                      { date: panel.dataset.date, channels: channels });
            } catch (e) {
                data = { success: false, message: "Cannot reach the server. Is Flask running?" };
            }

            if (!data.success) {
                showMessage(data.message, "error");
                panel.querySelectorAll("button").forEach(function (b) { b.disabled = false; });
                return;
            }

            const lines = [];
            if (data.summary.email) lines.push(describe("Email", data.summary.email));
            if (data.summary.sms) lines.push(describe("SMS", data.summary.sms));
            let text = lines.join(". ") + ".";
            if (data.error) text += " Problem: " + data.error;

            sessionStorage.setItem("notifyResult",
                JSON.stringify({ text: text, type: data.error ? "error" : "success" }));
            window.location.reload();
        });
    });

    // Test email
    const testBtn = document.getElementById("testBtn");
    const testTo = document.getElementById("testTo");
    testBtn.addEventListener("click", async function () {
        const to = testTo.value.trim();
        if (!to) { showMessage("Type an email address first.", "error"); return; }

        testBtn.disabled = true;
        let data;
        try { data = await postJSON("/api/notifications/test-email", { to: to }); }
        catch (e) { data = { success: false, message: "Cannot reach the server." }; }

        if (data.success) {
            const text = data.mode === "sent"
                ? "Test email sent to " + to + ". Check the inbox (and spam)."
                : "Demo mode: the test email was simulated. Nothing was sent.";
            sessionStorage.setItem("notifyResult", JSON.stringify({ text: text, type: "success" }));
            window.location.reload();
        } else {
            showMessage(data.message, "error");
            testBtn.disabled = false;
        }
    });
})();
