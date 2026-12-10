(() => {
    "use strict";

    const isNative = window.Capacitor?.isNativePlatform?.() === true;
    if (!isNative) return;

    const plugin = window.Capacitor?.Plugins?.LocalNotifications;
    const OWNED_KEY = "kiranaiReminder";
    let latestReminders = [];
    let controlWrap = null;
    let statusNode = null;
    let enableButton = null;
    let hideTimer = null;

    function ensureControl() {
        if (controlWrap || !document.body) return;

        controlWrap = document.createElement("div");
        controlWrap.id = "kiranai-native-reminder-control";
        controlWrap.setAttribute("role", "status");
        controlWrap.style.cssText = [
            "position:fixed",
            "right:16px",
            "bottom:calc(84px + env(safe-area-inset-bottom, 0px))",
            "z-index:99998",
            "display:none",
            "align-items:center",
            "gap:10px",
            "padding:11px 13px",
            "border:1px solid rgba(135,157,255,.28)",
            "border-radius:16px",
            "background:linear-gradient(135deg,#172b60,#20205a)",
            "color:#f7f8ff",
            "box-shadow:0 12px 32px rgba(3,8,28,.34)",
            "font:600 13px/1.35 system-ui,sans-serif",
            "max-width:calc(100vw - 32px)",
            "transition:opacity .2s ease,transform .2s ease"
        ].join(";");

        statusNode = document.createElement("span");
        statusNode.id = "kiranai-native-reminder-status";
        statusNode.textContent = "Enable phone reminders";

        enableButton = document.createElement("button");
        enableButton.type = "button";
        enableButton.textContent = "Enable";
        enableButton.style.cssText = [
            "flex:0 0 auto",
            "border:0",
            "border-radius:11px",
            "padding:10px 15px",
            "background:#67e8f9",
            "color:#082f49",
            "font:700 13px system-ui,sans-serif",
            "cursor:pointer"
        ].join(";");
        enableButton.addEventListener("click", enable);

        controlWrap.append(statusNode, enableButton);
        document.body.appendChild(controlWrap);
    }

    function showControl(message, options = {}) {
        ensureControl();
        if (!controlWrap) return;
        if (hideTimer) clearTimeout(hideTimer);
        statusNode.textContent = message;
        enableButton.hidden = options.showButton === false || !plugin;
        controlWrap.style.display = "flex";
        controlWrap.style.opacity = "1";
        controlWrap.style.transform = "translateY(0)";
        if (options.autoHideMs) {
            hideTimer = window.setTimeout(hideControl, options.autoHideMs);
        }
    }

    function hideControl() {
        if (hideTimer) {
            clearTimeout(hideTimer);
            hideTimer = null;
        }
        if (controlWrap) {
            controlWrap.style.opacity = "0";
            controlWrap.style.transform = "translateY(8px)";
            window.setTimeout(() => {
                if (controlWrap) controlWrap.style.display = "none";
            }, 220);
        }
    }

    function numericId(value) {
        const input = String(value);
        let hash = 2166136261;
        for (let i = 0; i < input.length; i++) {
            hash ^= input.charCodeAt(i);
            hash = Math.imul(hash, 16777619);
        }
        return (hash >>> 0) & 0x7fffffff || 1;
    }

    function reminderNotification(reminder) {
        const at = new Date(reminder.remind_at);
        if (!Number.isFinite(at.getTime()) || at.getTime() <= Date.now()) return null;
        return {
            id: numericId(reminder.id),
            title: String(reminder.title || "KiranAI Reminder").slice(0, 100),
            body: String(reminder.description || "You have a scheduled reminder.").slice(0, 400),
            schedule: { at },
            extra: {
                [OWNED_KEY]: true,
                reminderId: String(reminder.id),
                remindAt: at.toISOString()
            }
        };
    }

    async function getPermission() {
        if (!plugin) throw new Error("Native notification plugin is unavailable in this APK. Rebuild the Android app with Local Notifications installed.");
        return plugin.checkPermissions();
    }

    async function enable() {
        if (!plugin) {
            showControl("Notifications are unavailable in this APK.", { showButton: false, autoHideMs: 4000 });
            return;
        }

        if (enableButton) enableButton.disabled = true;
        try {
            let permission = await plugin.checkPermissions();
            if (permission.display !== "granted") {
                permission = await plugin.requestPermissions();
            }

            if (permission.display === "granted") {
                await sync(latestReminders);
                showControl("Phone reminders enabled", { showButton: false, autoHideMs: 1800 });
            } else {
                showControl("Permission not granted. Allow notifications in Android settings.", { showButton: true });
            }
        } catch (error) {
            console.error("KiranAI native notification permission error:", error);
            showControl(error.message || "Could not enable phone reminders.", { showButton: false, autoHideMs: 4500 });
        } finally {
            if (enableButton) enableButton.disabled = false;
        }
    }

    async function sync(reminders) {
        latestReminders = Array.isArray(reminders) ? reminders : [];
        if (!plugin) {
            showControl("Notifications are unavailable in this APK.", { showButton: false, autoHideMs: 4000 });
            return;
        }

        try {
            const permission = await getPermission();
            if (permission.display !== "granted") {
                showControl("Enable phone reminders", { showButton: true });
                return;
            }

            // Permission is already granted: never leave the persistent Enable banner on screen.
            hideControl();

            const pendingResult = await plugin.getPending();
            const pending = pendingResult?.notifications || [];
            const ownedPending = pending.filter(item => item.extra?.[OWNED_KEY] === true);
            const desired = latestReminders
                .filter(item => item && !item.is_completed)
                .map(reminderNotification)
                .filter(Boolean);

            const desiredIds = new Set(desired.map(item => item.id));
            const cancelIds = ownedPending
                .filter(item => !desiredIds.has(item.id) ||
                    desired.some(wanted => wanted.id === item.id &&
                        wanted.extra.remindAt !== item.extra?.remindAt))
                .map(item => ({ id: item.id }));

            if (cancelIds.length) {
                await plugin.cancel({ notifications: cancelIds });
            }

            const pendingIds = new Set(
                ownedPending
                    .filter(item => !cancelIds.some(cancelled => cancelled.id === item.id))
                    .map(item => item.id)
            );
            const toSchedule = desired.filter(item => !pendingIds.has(item.id));
            if (toSchedule.length) {
                await plugin.schedule({ notifications: toSchedule });
            }
        } catch (error) {
            console.error("KiranAI native reminder sync failed:", error);
            showControl("Could not sync reminders. Open Calendar to retry.", { showButton: false, autoHideMs: 4000 });
        }
    }

    async function handleNotificationTap(event) {
        const extra = event?.notification?.extra || {};
        if (extra[OWNED_KEY] !== true) return;
        window.location.hash = "calendar";
        window.setTimeout(() => {
            if (typeof window.loadKiranAICalendar === "function") {
                window.loadKiranAICalendar();
            }
        }, 250);
    }

    async function init() {
        ensureControl();

        if (!plugin) {
            showControl("Notifications are unavailable in this APK.", { showButton: false, autoHideMs: 4500 });
            return;
        }

        plugin.addListener("localNotificationActionPerformed", handleNotificationTap)
            .catch(error => console.error("Notification tap listener failed:", error));

        try {
            const permission = await plugin.checkPermissions();
            if (permission.display === "granted") {
                hideControl();
            } else {
                showControl("Enable phone reminders", { showButton: true });
            }
        } catch (error) {
            console.warn("Could not check notification permission:", error);
            showControl("Could not check notification permission.", { showButton: false, autoHideMs: 4000 });
        }
    }

    window.KiranAINativeReminders = { sync, enable };
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init, { once: true });
    } else {
        init();
    }
})();