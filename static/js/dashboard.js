// ===== SmartAttend - Dashboard JavaScript =====

// 1. Open and close the sidebar on small screens
const sidebar = document.getElementById("sidebar");
const overlay = document.getElementById("overlay");
const menuBtn = document.getElementById("menuBtn");

function openSidebar() {
    sidebar.classList.add("open");
    overlay.classList.add("show");
}
function closeSidebar() {
    sidebar.classList.remove("open");
    overlay.classList.remove("show");
}

if (menuBtn) menuBtn.addEventListener("click", openSidebar);
if (overlay) overlay.addEventListener("click", closeSidebar);

// 2. Show today's date in the top bar
const todayDate = document.getElementById("todayDate");
if (todayDate) {
    const now = new Date();
    todayDate.textContent = now.toLocaleDateString("en-IN", {
        weekday: "long", day: "numeric", month: "long", year: "numeric"
    });
}

// 3. Count-up animation for the stat numbers
document.querySelectorAll(".count").forEach(function (el) {
    const target = parseInt(el.dataset.target, 10);
    const duration = 1000;                 // 1 second
    const startTime = performance.now();

    function update(currentTime) {
        const progress = Math.min((currentTime - startTime) / duration, 1);
        el.textContent = Math.floor(progress * target);
        if (progress < 1) {
            requestAnimationFrame(update);
        } else {
            el.textContent = target;
        }
    }
    requestAnimationFrame(update);
});
