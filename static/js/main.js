// ===== SmartAttend - Main JavaScript =====

// 1. Mobile menu: open and close when the menu button is clicked
const menuToggle = document.getElementById("menuToggle");
const navLinks = document.getElementById("navLinks");

if (menuToggle && navLinks) {
    menuToggle.addEventListener("click", function () {
        navLinks.classList.toggle("open");
    });

    // Close the menu when a link is clicked
    navLinks.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", function () {
            navLinks.classList.remove("open");
        });
    });
}

// 2. Add a shadow to the navbar when the page is scrolled
const navbar = document.getElementById("navbar");

window.addEventListener("scroll", function () {
    if (navbar) {
        if (window.scrollY > 10) {
            navbar.classList.add("scrolled");
        } else {
            navbar.classList.remove("scrolled");
        }
    }
});

