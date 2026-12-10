(() => {
    "use strict";

    const IS_NATIVE_APP =
        window.Capacitor?.isNativePlatform?.() === true;

    // Web browser uses the current FastAPI origin.
    // Capacitor Android uses the deployed backend.
    const API_BASE = IS_NATIVE_APP
        ? "https://ai-document-assistant-rag-660a.onrender.com"
        : window.location.origin;

    const API = `${API_BASE}/api/v1/calendar`;

    const state = {
        events: [],
        reminders: [],
        currentDate: new Date(),
        selectedDate: new Date(),
        editingEventId: null
    };

    const $ = (id) => document.getElementById(id);

    async function request(path, options = {}) {
        const response = await fetch(`${API}${path}`, {
            ...options,
            credentials: "include",
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {})
            }
        });

        let data = {};
        try {
            data = await response.json();
        } catch {
            // The server may return an empty response.
        }

        if (!response.ok) {
            throw new Error(data.detail || `Request failed (${response.status})`);
        }

        return data;
    }

    function localDateKey(date) {
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, "0");
        const day = String(date.getDate()).padStart(2, "0");
        return `${year}-${month}-${day}`;
    }

    function escapeHTML(value = "") {
        return String(value).replace(/[&<>"']/g, (char) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[char]);
    }

    function formatTime(value) {
        return new Date(value).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit"
        });
    }

    function showMessage(message, isError = false) {
        const element = $("calendarMessage");
        if (!element) {
            alert(message);
            return;
        }

        element.textContent = message;
        element.classList.toggle("error", isError);
        element.hidden = false;

        window.setTimeout(() => {
            element.hidden = true;
        }, 4000);
    }

    async function loadCalendarData() {
        try {
            const [eventsData, remindersData] = await Promise.all([
                request("/events"),
                request("/reminders")
            ]);

            state.events = eventsData.events || [];
            state.reminders = remindersData.reminders || [];
            if (IS_NATIVE_APP) { window.KiranAINativeReminders?.sync(state.reminders); } else { window.KiranAIWebReminders?.sync(state.reminders); }

            renderCalendar();
            renderSelectedDay();
            renderReminders();
            updateCalendarStats();
        } catch (error) {
            console.error("Calendar loading failed:", error);
            showMessage(error.message, true);
        }
    }

    function renderCalendar() {
        const grid = $("calendarGrid");
        const monthLabel = $("calendarMonthLabel");

        if (!grid || !monthLabel) return;

        const year = state.currentDate.getFullYear();
        const month = state.currentDate.getMonth();

        monthLabel.textContent = state.currentDate.toLocaleDateString(
            undefined,
            { month: "long", year: "numeric" }
        );

        const firstDay = new Date(year, month, 1);
        const startOffset = firstDay.getDay();
        const daysInMonth = new Date(year, month + 1, 0).getDate();

        const todayKey = localDateKey(new Date());
        const selectedKey = localDateKey(state.selectedDate);

        let html = "";

        for (let i = 0; i < 42; i++) {
            const dayNumber = i - startOffset + 1;
            const date = new Date(year, month, dayNumber);
            const inMonth = dayNumber >= 1 && dayNumber <= daysInMonth;
            const key = localDateKey(date);

            const events = state.events.filter(
                event => localDateKey(new Date(event.starts_at)) === key
            );

            const reminders = state.reminders.filter(
                reminder =>
                    !reminder.is_completed &&
                    localDateKey(new Date(reminder.remind_at)) === key
            );

            const classes = [
                "calendar-day",
                inMonth ? "" : "outside-month",
                key === todayKey ? "today" : "",
                key === selectedKey ? "selected" : ""
            ].filter(Boolean).join(" ");

            html += `
                <button type="button"
                    class="${classes}"
                    data-calendar-date="${key}"
                    ${inMonth ? "" : "disabled"}>
                    <span class="calendar-day-number">${date.getDate()}</span>
                    <span class="calendar-day-dots">
                        ${events.length ? `<i class="event-dot"></i>` : ""}
                        ${reminders.length ? `<i class="reminder-dot"></i>` : ""}
                    </span>
                    ${events.length
                        ? `<span class="calendar-day-count">${events.length} event${events.length === 1 ? "" : "s"}</span>`
                        : ""}
                </button>
            `;
        }

        grid.innerHTML = html;
    }

    function renderSelectedDay() {
        const container = $("calendarDayEvents");
        const heading = $("calendarSelectedDate");

        if (!container || !heading) return;

        const key = localDateKey(state.selectedDate);

        heading.textContent = state.selectedDate.toLocaleDateString(
            undefined,
            { weekday: "long", day: "numeric", month: "long", year: "numeric" }
        );

        const events = state.events.filter(
            event => localDateKey(new Date(event.starts_at)) === key
        );

        const reminders = state.reminders.filter(
            reminder => localDateKey(new Date(reminder.remind_at)) === key
        );

        if (!events.length && !reminders.length) {
            container.innerHTML = `
                <div class="calendar-empty">
                    <span class="calendar-empty-icon" aria-label="${state.selectedDate.toLocaleDateString(undefined, { month: "long", day: "numeric" })}">
                        <span class="calendar-empty-icon-month">${escapeHTML(state.selectedDate.toLocaleDateString(undefined, { month: "short" }))}</span>
                        <strong>${state.selectedDate.getDate()}</strong>
                    </span>
                    <p>No events or reminders for this day.</p>
                </div>`;
            return;
        }

        const eventHTML = events.map(event => `
            <article class="calendar-item">
                <div class="calendar-item-marker event-marker"></div>
                <div class="calendar-item-content">
                    <strong>${escapeHTML(event.title)}</strong>
                    <span>${event.is_all_day ? "All day" : formatTime(event.starts_at)}</span>
                    ${event.location
                        ? `<small>${escapeHTML(event.location)}</small>` : ""}
                    ${event.description
                        ? `<p>${escapeHTML(event.description)}</p>` : ""}
                </div>
                <div class="calendar-item-actions">
                    <button type="button" data-edit-event="${event.id}">Edit</button>
                    <button type="button" data-delete-event="${event.id}">Delete</button>
                </div>
            </article>
        `).join("");

        const reminderHTML = reminders.map(reminder => `
            <article class="calendar-item">
                <div class="calendar-item-marker reminder-marker"></div>
                <div class="calendar-item-content">
                    <strong>${escapeHTML(reminder.title)}</strong>
                    <span>${formatTime(reminder.remind_at)}</span>
                    <small>${reminder.is_completed ? "Completed" : "Pending"}</small>
                </div>
                <div class="calendar-item-actions">
                    ${reminder.is_completed ? "" :
                        `<button type="button" data-complete-reminder="${reminder.id}">Complete</button>`}
                    <button type="button" data-delete-reminder="${reminder.id}">Delete</button>
                </div>
            </article>
        `).join("");

        container.innerHTML = eventHTML + reminderHTML;
    }

    function renderReminders() {
        const container = $("calendarReminderList");
        if (!container) return;

        const sorted = [...state.reminders].sort(
            (a, b) => new Date(a.remind_at) - new Date(b.remind_at)
        );

        if (!sorted.length) {
            container.innerHTML = `<div class="calendar-empty">No reminders yet.</div>`;
            return;
        }

        container.innerHTML = sorted.map(reminder => `
            <article class="calendar-reminder-row ${reminder.is_completed ? "completed" : ""}">
                <div>
                    <strong>${escapeHTML(reminder.title)}</strong>
                    <span>${new Date(reminder.remind_at).toLocaleString()}</span>
                </div>
                <div class="calendar-item-actions">
                    ${reminder.is_completed ? "Completed" :
                        `<button type="button" data-complete-reminder="${reminder.id}">Complete</button>`}
                    <button type="button" data-delete-reminder="${reminder.id}">Delete</button>
                </div>
            </article>
        `).join("");
    }

    function updateCalendarStats() {
        const pending = state.reminders.filter(r => !r.is_completed).length;

        if ($("calendarEventCount")) {
            $("calendarEventCount").textContent = state.events.length;
        }

        if ($("calendarReminderCount")) {
            $("calendarReminderCount").textContent = pending;
        }
    }

    function openEventForm(event = null) {
        const form = $("calendarEventForm");
        if (!form) return;

        state.editingEventId = event?.id || null;
        form.reset();

        $("calendarModalTitle").textContent = event
            ? "Edit Event"
            : "Create Event";

        $("calendarEventTitle").value = event?.title || "";
        $("calendarEventDescription").value = event?.description || "";
        $("calendarEventLocation").value = event?.location || "";
        $("calendarEventAllDay").checked = event?.is_all_day || false;

        const start = event
            ? new Date(event.starts_at)
            : new Date(state.selectedDate);

        start.setHours(9, 0, 0, 0);

        $("calendarEventStart").value = toLocalInputValue(
            event ? new Date(event.starts_at) : start
        );

        $("calendarEventEnd").value = event?.ends_at
            ? toLocalInputValue(new Date(event.ends_at))
            : "";

        $("calendarEventModal").hidden = false;
        $("calendarEventModal").classList.add("open");
    }

    function toLocalInputValue(date) {
        const adjusted = new Date(
            date.getTime() - date.getTimezoneOffset() * 60000
        );
        return adjusted.toISOString().slice(0, 16);
    }

    function closeEventForm() {
        const modal = $("calendarEventModal");
        if (!modal) return;
        modal.classList.remove("open");
        modal.hidden = true;
    }

    async function saveEvent(event) {
        event.preventDefault();

        const startsAt = $("calendarEventStart").value;
        const endsAt = $("calendarEventEnd").value;

        const payload = {
            title: $("calendarEventTitle").value.trim(),
            description: $("calendarEventDescription").value.trim() || null,
            location: $("calendarEventLocation").value.trim() || null,
            starts_at: new Date(startsAt).toISOString(),
            ends_at: endsAt ? new Date(endsAt).toISOString() : null,
            is_all_day: $("calendarEventAllDay").checked,
            timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata"
        };

        try {
            if (state.editingEventId) {
                await request(`/events/${state.editingEventId}`, {
                    method: "PATCH",
                    body: JSON.stringify(payload)
                });
                showMessage("Event updated successfully.");
            } else {
                await request("/events", {
                    method: "POST",
                    body: JSON.stringify(payload)
                });
                showMessage("Event created successfully.");
            }

            closeEventForm();
            await loadCalendarData();
        } catch (error) {
            showMessage(error.message, true);
        }
    }

    async function createReminder(event) {
        event.preventDefault();

        const title = $("calendarReminderTitle").value.trim();
        const remindAt = $("calendarReminderTime").value;

        if (!title || !remindAt) {
            showMessage("Enter a reminder title and date/time.", true);
            return;
        }

        try {
            await request("/reminders", {
                method: "POST",
                body: JSON.stringify({
                    title,
                    description: $("calendarReminderDescription").value.trim() || null,
                    remind_at: new Date(remindAt).toISOString()
                })
            });

            $("calendarReminderForm").reset();
            showMessage("Reminder saved successfully.");
            await loadCalendarData();
        } catch (error) {
            showMessage(error.message, true);
        }
    }

    async function deleteEvent(id) {
        if (!confirm("Delete this event?")) return;

        try {
            await request(`/events/${id}`, { method: "DELETE" });
            showMessage("Event deleted.");
            await loadCalendarData();
        } catch (error) {
            showMessage(error.message, true);
        }
    }

    async function deleteReminder(id) {
        if (!confirm("Delete this reminder?")) return;

        try {
            await request(`/reminders/${id}`, { method: "DELETE" });
            showMessage("Reminder deleted.");
            await loadCalendarData();
        } catch (error) {
            showMessage(error.message, true);
        }
    }

    async function completeReminder(id) {
        try {
            await request(`/reminders/${id}`, {
                method: "PATCH",
                body: JSON.stringify({ is_completed: true })
            });

            showMessage("Reminder marked as completed.");
            await loadCalendarData();
        } catch (error) {
            showMessage(error.message, true);
        }
    }

    function initialize() {
        if (window.kiranAICalendarInitialized) return;
        if (!$("calendarGrid")) return;

        window.kiranAICalendarInitialized = true;

        $("calendarPrevBtn")?.addEventListener("click", () => {
            state.currentDate.setMonth(state.currentDate.getMonth() - 1);
            renderCalendar();
        });

        $("calendarNextBtn")?.addEventListener("click", () => {
            state.currentDate.setMonth(state.currentDate.getMonth() + 1);
            renderCalendar();
        });

        $("calendarTodayBtn")?.addEventListener("click", () => {
            state.currentDate = new Date();
            state.selectedDate = new Date();
            renderCalendar();
            renderSelectedDay();
        });

        $("calendarAddEventBtn")?.addEventListener("click", () => openEventForm());
        $("calendarCloseEventBtn")?.addEventListener("click", closeEventForm);
        $("calendarCancelEventBtn")?.addEventListener("click", closeEventForm);
        $("calendarEventForm")?.addEventListener("submit", saveEvent);
        $("calendarReminderForm")?.addEventListener("submit", createReminder);

        $("calendarGrid")?.addEventListener("click", event => {
            const button = event.target.closest("[data-calendar-date]");
            if (!button) return;

            const [year, month, day] = button.dataset.calendarDate.split("-").map(Number);
            state.selectedDate = new Date(year, month - 1, day);
            renderCalendar();
            renderSelectedDay();
        });

        document.addEventListener("click", event => {
            const edit = event.target.closest("[data-edit-event]");
            const deleteEventButton = event.target.closest("[data-delete-event]");
            const complete = event.target.closest("[data-complete-reminder]");
            const deleteReminderButton = event.target.closest("[data-delete-reminder]");

            if (edit) {
                const selected = state.events.find(item => item.id === edit.dataset.editEvent);
                if (selected) openEventForm(selected);
            }

            if (deleteEventButton) deleteEvent(deleteEventButton.dataset.deleteEvent);
            if (complete) completeReminder(complete.dataset.completeReminder);
            if (deleteReminderButton) deleteReminder(deleteReminderButton.dataset.deleteReminder);
        });

        window.addEventListener("hashchange", () => {
            if (window.location.hash === "#calendar") {
                loadCalendarData();
            }
        });

        if (window.location.hash === "#calendar") {
            loadCalendarData();
        }
    }

    window.initializeKiranAICalendar = initialize;
    window.loadKiranAICalendar = loadCalendarData;

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize);
    } else {
        initialize();
    }
})();
