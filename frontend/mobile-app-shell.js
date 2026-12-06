/* KiranAI mobile app shell. Navigation-only; does not call or alter APIs. */
(() => {
    "use strict";

    function initKiranAIMobileShell() {
        const app = document.getElementById("appLayout");
        const menuToggle = document.getElementById("menuToggle");
        const sidebar = document.getElementById("sidebar");
        if (!app || !menuToggle || !sidebar || document.getElementById("kiranaiMobileBottomNav")) return;

        const nav = document.createElement("nav");
        nav.id = "kiranaiMobileBottomNav";
        nav.className = "kiranai-mobile-bottom-nav";
        nav.setAttribute("aria-label", "Mobile primary navigation");
        nav.innerHTML = `
            <a href="#dashboard" data-mobile-route="dashboard"><span class="mobile-nav-icon" aria-hidden="true">⌂</span><span>Home</span></a>
            <a href="#centralAssistant" data-mobile-route="centralAssistant"><span class="mobile-nav-icon" aria-hidden="true">✦</span><span>AI Chat</span></a>
            <a href="#documents" data-mobile-route="documents"><span class="mobile-nav-icon" aria-hidden="true">▤</span><span>Files</span></a>
            <a href="#calendar" data-mobile-route="calendar"><span class="mobile-nav-icon" aria-hidden="true">▦</span><span>Calendar</span></a>
            <button type="button" id="kiranaiMobileMore" aria-label="Open all navigation"><span class="mobile-nav-icon" aria-hidden="true">☰</span><span>More</span></button>
        `;
        app.appendChild(nav);

        const more = nav.querySelector("#kiranaiMobileMore");
        more.addEventListener("click", () => menuToggle.click());

        function updateActive() {
            const route = (location.hash || "#dashboard").slice(1);
            nav.querySelectorAll("[data-mobile-route]").forEach(link => {
                const active = link.dataset.mobileRoute === route ||
                    (route === "upload" && link.dataset.mobileRoute === "documents") ||
                    (route === "assistant" && link.dataset.mobileRoute === "centralAssistant");
                link.classList.toggle("active", active);
                if (active) link.setAttribute("aria-current", "page");
                else link.removeAttribute("aria-current");
            });
        }
        nav.addEventListener("click", event => {
            const link = event.target.closest("a[data-mobile-route]");
            if (link) {
                const target = document.getElementById(link.dataset.mobileRoute);
                if (target) {
                    // Let the existing hash navigation controller select the section.
                    requestAnimationFrame(updateActive);
                }
            }
        });
        window.addEventListener("hashchange", updateActive);
        window.addEventListener("resize", updateActive, { passive: true });
        updateActive();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initKiranAIMobileShell, { once: true });
    } else {
        initKiranAIMobileShell();
    }
})();