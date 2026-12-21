// ===== SmartAttend - Student registration page =====

const form = document.getElementById("studentForm");
const submitBtn = document.getElementById("submitBtn");
const messageBox = document.getElementById("formMessage");
const resultCard = document.getElementById("resultCard");
const credUser = document.getElementById("credUser");
const credPass = document.getElementById("credPass");

function showMessage(text, type) {
    messageBox.textContent = text;
    messageBox.className = "alert " + type;
    messageBox.hidden = false;
}

function hideMessage() {
    messageBox.hidden = true;
}

// Hide the old password card when the admin starts a new form
form.addEventListener("reset", function () {
    hideMessage();
});

form.addEventListener("submit", async function (event) {
    event.preventDefault();
    hideMessage();

    const payload = {
        name: form.name.value.trim(),
        roll_number: form.roll_number.value.trim(),
        branch: form.branch.value,
        semester: form.semester.value,
        email: form.email.value.trim(),
        parent_phone: form.parent_phone.value.trim(),
        consent: form.consent.checked
    };

    // Quick checks in the browser (the server checks everything again)
    if (!payload.name || !payload.roll_number || !payload.branch ||
        !payload.semester || !payload.email || !payload.parent_phone) {
        showMessage("Please fill in all the fields.", "error");
        return;
    }
    if (!payload.consent) {
        showMessage("Please tick the consent box. Consent is required before registering a student.", "error");
        return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Saving...";

    try {
        const response = await fetch("/api/students", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        // If the session expired, Flask sends a JSON error with status 401
        const data = await response.json();

        if (data.success) {
            credUser.textContent = data.username;
            credPass.textContent = data.temp_password;
            resultCard.hidden = false;
            resultCard.scrollIntoView({ behavior: "smooth", block: "start" });
            form.reset();
            hideMessage();
        } else {
            resultCard.hidden = true;
            showMessage(data.message, "error");
        }
    } catch (error) {
        showMessage("Cannot reach the server. Make sure Flask is running.", "error");
    }

    submitBtn.disabled = false;
    submitBtn.innerHTML = '<i class="fa-solid fa-user-plus"></i> Register Student';
});