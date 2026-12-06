(() => {
    "use strict";

    // Browser notifications for local web testing only.
    // They can fire while this browser tab remains open; they are not
    // a background push service and cannot run after the browser is closed.
    const timers = new Map();
    let latestReminders = [];
    let permissionButton = null;
    let statusText = null;

    function isSupported() {
        return "Notification" in window;
    }

    // KIRANAI_REMINDER_TOAST_AUTOHIDE_V9
    let hideStatusTimer = null;
    function setStatus(message) {
        if (statusText) {
            statusText.textContent = message;
            const wrap = document.getElementById("kiranai-web-reminder-control");
            if (hideStatusTimer) clearTimeout(hideStatusTimer);
            if (wrap) {
                wrap.style.display = "flex";
                hideStatusTimer = setTimeout(() => {
                    wrap.style.display = "none";
                }, 3500);
            }
        }
    }

    function createPermissionControl() {
        if (permissionButton || !document.body) return;

        const wrap = document.createElement("div");
        wrap.id = "kiranai-web-reminder-control";
        wrap.style.cssText = [
            "position:fixed", "right:18px", "bottom:18px", "z-index:99999",
            "display:flex", "align-items:center", "gap:10px",
            "padding:10px 12px", "border-radius:12px",
            "background:#172554", "color:#fff",
            "box-shadow:0 8px 28px rgba(15,23,42,.22)",
            "font:13px/1.35 Arial,sans-serif", "max-width:calc(100vw - 36px)"
        ].join(";");

        statusText = document.createElement("span");
        statusText.textContent = isSupported()
            ? (Notification.permission === "granted"
                ? "Browser reminders enabled"
                : "Enable browser reminders")
            : "Browser notifications unavailable";

        permissionButton = document.createElement("button");
        permissionButton.type = "button";
        permissionButton.textContent = "Enable";
        permissionButton.style.cssText = [
            "border:0", "border-radius:8px", "padding:7px 11px",
            "background:#67e8f9", "color:#082f49",
            "font-weight:700", "cursor:pointer"
        ].join(";");

        permissionButton.addEventListener("click", async () => {
            if (!isSupported()) {
                setStatus("This browser does not support notifications.");
                permissionButton.hidden = true;
                return;
            }

            try {
                const result = await Notification.requestPermission();
                if (result === "granted") {
                    setStatus("Browser reminders enabled");
                    permissionButton.hidden = true;
                    sync(latestReminders);
                } else {
                    setStatus("Permission not granted. You can enable it in browser site settings.");
                }
            } catch (error) {
                console.error("Notification permission request failed:", error);
                setStatus("Could not request notification permission.");
            }
        });

        wrap.append(statusText, permissionButton);
        document.body.appendChild(wrap);

        if (!isSupported() || Notification.permission === "granted") {
            permissionButton.hidden = true;
        }
        if (isSupported() && Notification.permission === "granted") {
            setStatus("Browser reminders enabled");
        }
    }

    function clearTimer(id) {
        const timer = timers.get(String(id));
        if (timer) {
            clearTimeout(timer);
            timers.delete(String(id));
        }
    }

    function scheduleOne(reminder) {
        const id = String(reminder.id);
        const dueAt = new Date(reminder.remind_at).getTime();
        if (!Number.isFinite(dueAt) || dueAt <= Date.now()) return;

        clearTimer(id);

        const arm = () => {
            const remaining = dueAt - Date.now();
            // setTimeout is limited to about 24.8 days; re-arm long waits.
            if (remaining > 2147000000) {
                timers.set(id, setTimeout(arm, 2147000000));
                return;
            }

            timers.set(id, setTimeout(() => {
                timers.delete(id);
                if (!isSupported() || Notification.permission !== "granted") return;

                try {
                    new Notification("KiranAI Reminder", {
                        body: String(reminder.title || "You have a reminder."),
                        tag: "kiranai-reminder-" + id,
                        icon: "./favicon.ico"
                    });
                } catch (error) {
                    console.error("Could not display reminder notification:", error);
                }
            }, Math.max(0, remaining)));
        };

        arm();
    }

    function sync(reminders) {
        latestReminders = Array.isArray(reminders) ? reminders : [];

        for (const id of timers.keys()) clearTimer(id);

        if (!isSupported() || Notification.permission !== "granted") {
            createPermissionControl();
            return;
        }

        latestReminders.forEach(reminder => {
            if (!reminder || reminder.is_completed) return;
            scheduleOne(reminder);
        });
    }

    function cancel(id) {
        clearTimer(id);
    }

    function init() {
        if (window.Capacitor?.isNativePlatform?.() === true) return;
        createPermissionControl();
        window.addEventListener("focus", () => sync(latestReminders));
        document.addEventListener("visibilitychange", () => {
            if (!document.hidden) sync(latestReminders);
        });
    }

    window.KiranAIWebReminders = { sync, cancel };
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init, { once: true });
    } else {
        init();
    }
})();
