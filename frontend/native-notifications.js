(() => {
    "use strict";

    const isNative = window.Capacitor?.isNativePlatform?.() === true;
    if (!isNative) return;

    const plugin = window.Capacitor?.Plugins?.LocalNotifications;
    const OWNED_KEY = "kiranaiReminder";
    let latestReminders = [];

    function setStatus(message) {
        const status = document.getElementById("kiranai-native-reminder-status");
        if (status) status.textContent = message;
    }

    function ensureControl() {
        if (document.getElementById("kiranai-native-reminder-control")) return;
        const wrap = document.createElement("div");
        wrap.id = "kiranai-native-reminder-control";
        wrap.style.cssText = "position:fixed;right:16px;bottom:84px;z-index:99998;display:flex;align-items:center;gap:9px;padding:10px 12px;border-radius:12px;background:#172554;color:#fff;box-shadow:0 8px 28px rgba(15,23,42,.22);font:13px/1.35 Arial,sans-serif;max-width:calc(100vw - 32px)";
        const status = document.createElement("span");
        status.id = "kiranai-native-reminder-status";
        status.textContent = "Enable phone reminders";
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = "Enable";
        button.style.cssText = "border:0;border-radius:8px;padding:7px 11px;background:#67e8f9;color:#082f49;font-weight:700";
        button.addEventListener("click", enable);
        wrap.append(status, button);
        document.body.appendChild(wrap);
    }

    function numericId(value) {
        // Stable positive 31-bit ID derived from the server reminder ID.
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
        if (!plugin) throw new Error("Native notification plugin is unavailable. Rebuild the Android app.");
        return plugin.checkPermissions();
    }

    async function enable() {
        try {
            if (!plugin) throw new Error("Native notification plugin is unavailable.");
            let permission = await plugin.checkPermissions();
            if (permission.display !== "granted") {
                permission = await plugin.requestPermissions();
            }
            if (permission.display === "granted") {
                setStatus("Phone reminders enabled");
                await sync(latestReminders);
            } else {
                setStatus("Permission not granted. Enable notifications in Android settings.");
            }
        } catch (error) {
            console.error("KiranAI native notification permission error:", error);
            setStatus(error.message || "Could not enable phone reminders.");
        }
    }

    async function sync(reminders) {
        latestReminders = Array.isArray(reminders) ? reminders : [];
        if (!plugin) {
            setStatus("Notification plugin unavailable. Rebuild the app.");
            return;
        }

        try {
            const permission = await getPermission();
            if (permission.display !== "granted") {
                ensureControl();
                return;
            }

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
            setStatus("Phone reminders are active");
        } catch (error) {
            console.error("KiranAI native reminder sync failed:", error);
            setStatus("Could not sync phone reminders. Open the calendar to retry.");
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

    function init() {
        ensureControl();
        if (!plugin) {
            setStatus("Native notification plugin unavailable");
            return;
        }
        plugin.addListener("localNotificationActionPerformed", handleNotificationTap)
            .catch(error => console.error("Notification tap listener failed:", error));
        plugin.checkPermissions().then(permission => {
            if (permission.display === "granted") setStatus("Phone reminders enabled");
        }).catch(error => console.warn("Could not check notification permission:", error));
    }

    window.KiranAINativeReminders = { sync, enable };
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init, { once: true });
    } else {
        init();
    }
})();
