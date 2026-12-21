// ===== SmartAttend - Login page JavaScript (connected to Flask) =====

const tabs = document.querySelectorAll(".role-tab");
const roleInput = document.getElementById("roleInput");
const loginTitle = document.getElementById("loginTitle");
const loginSub = document.getElementById("loginSub");
const usernameLabel = document.getElementById("usernameLabel");
const usernameInput = document.getElementById("username");
const passwordInput = document.getElementById("password");
const togglePass = document.getElementById("togglePass");
const form = document.getElementById("loginForm");
const message = document.getElementById("formMessage");
const submitBtn = form.querySelector("button[type='submit']");

// Text that changes for each role
const roleText = {
    admin: {
        title: "Admin Login",
        sub: "Sign in to manage students, teachers and reports.",
        label: "Username",
        placeholder: "Enter admin username"
    },
    teacher: {
        title: "Teacher Login",
        sub: "Sign in to view attendance records and analytics.",
        label: "Email or Username",
        placeholder: "Enter teacher email or username"
    },
    student: {
        title: "Student Login",
        sub: "Sign in to mark attendance and view your records.",
        label: "Roll Number or Username",
        placeholder: "Enter your roll number"
    }
};

// 1. Switch between Admin / Teacher / Student tabs
tabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
        tabs.forEach(function (t) { t.classList.remove("active"); });
        tab.classList.add("active");

        const role = tab.dataset.role;
        roleInput.value = role;
        loginTitle.textContent = roleText[role].title;
        loginSub.textContent = roleText[role].sub;
        usernameLabel.textContent = roleText[role].label;
        usernameInput.placeholder = roleText[role].placeholder;
        hideMessage();
    });
});

// 2. Show / hide password
togglePass.addEventListener("click", function () {
    const icon = togglePass.querySelector("i");
    if (passwordInput.type === "password") {
        passwordInput.type = "text";
        icon.className = "fa-solid fa-eye-slash";
    } else {
        passwordInput.type = "password";
        icon.className = "fa-solid fa-eye";
    }
});

// 3. Message helpers
function showMessage(text, type) {
    message.textContent = text;
    message.className = "form-message show " + type;
}
function hideMessage() {
    message.className = "form-message";
}

// 4. Send the login to Flask
form.addEventListener("submit", async function (event) {
    event.preventDefault();   // stop the page from reloading

    const username = usernameInput.value.trim();
    const password = passwordInput.value;

    if (username === "" || password.trim() === "") {
        showMessage("Please enter both username and password.", "error");
        return;
    }

    submitBtn.disabled = true;
    showMessage("Checking your details...", "info");

    try {
        const response = await fetch("/api/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                role: roleInput.value,
                username: username,
                password: password
            })
        });

        const data = await response.json();

        if (data.success) {
            showMessage("Login successful. Redirecting...", "info");
            window.location.href = data.redirect;
        } else {
            showMessage(data.message, "error");
        }
    } catch (error) {
        showMessage("Cannot reach the server. Make sure Flask is running and you opened http://127.0.0.1:5000", "error");
    }

    submitBtn.disabled = false;
});
// "Forgot password?" shows what to do for each role
const forgotLink = document.getElementById("forgotLink");
if (forgotLink) {
    forgotLink.addEventListener("click", function (event) {
        event.preventDefault();
        const help = {
            student: "Students: ask the admin to reset your password. You will get a new temporary password and must change it at your next login.",
            teacher: "Teachers: ask the admin to reset your password. You will get a new temporary password and must change it at your next login.",
            admin: "Admin: ask the person who manages the SmartAttend computer to reset the admin password. Student and teacher passwords are reset by the admin from the Students and Teachers pages.",
        };
        showMessage(help[roleInput.value], "info");
    });
}
    