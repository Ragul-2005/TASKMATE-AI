let currentMonth = new Date();
currentMonth.setDate(1);
currentMonth.setHours(0, 0, 0, 0);

let selectedDate = new Date();
selectedDate.setHours(0, 0, 0, 0);
let calendarTasks = [];

function dateKey(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
}

function monthKey(date) {
    return dateKey(date).slice(0, 7);
}

function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, (character) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function taskDate(value) {
    if (!value) return "";
    return String(value).slice(0, 10);
}

function tasksForDate(key) {
    return {
        assigned: calendarTasks.filter(task =>
            taskDate(task.deadline) === key
        ),
        completed: calendarTasks.filter(task =>
            task.completed && taskDate(task.completed_at) === key
        )
    };
}

function renderCalendarGrid() {
    const grid = document.getElementById("calendarGrid");
    const title = document.getElementById("monthTitle");
    const selectedKey = dateKey(selectedDate);
    const todayKey = dateKey(new Date());
    const firstDay = new Date(
        currentMonth.getFullYear(),
        currentMonth.getMonth(),
        1
    );
    const gridStart = new Date(firstDay);
    gridStart.setDate(firstDay.getDate() - firstDay.getDay());

    title.textContent = currentMonth.toLocaleDateString("en-IN", {
        month: "long",
        year: "numeric"
    });

    const cells = [];
    for (let index = 0; index < 42; index += 1) {
        const date = new Date(gridStart);
        date.setDate(gridStart.getDate() + index);
        const key = dateKey(date);
        const dayTasks = tasksForDate(key);
        const outside = date.getMonth() !== currentMonth.getMonth();
        const classes = [
            "calendar-day",
            outside ? "outside" : "",
            key === todayKey ? "today" : "",
            key === selectedKey ? "selected" : ""
        ].filter(Boolean).join(" ");

        const dots = [
            dayTasks.assigned.length
                ? '<span title="Assigned task"></span>'
                : "",
            dayTasks.completed.length
                ? '<span class="completed-dot" title="Completed task"></span>'
                : ""
        ].join("");

        cells.push(`
            <button class="${classes}" type="button"
                    data-date="${key}"
                    aria-label="${date.toLocaleDateString("en-IN", {
                        day: "numeric",
                        month: "long",
                        year: "numeric"
                    })}">
                <span class="calendar-day-number">${date.getDate()}</span>
                <span class="calendar-dots">${dots}</span>
            </button>
        `);
    }

    grid.innerHTML = cells.join("");
    grid.querySelectorAll("[data-date]").forEach((button) => {
        button.addEventListener("click", () => {
            selectedDate = new Date(`${button.dataset.date}T00:00:00`);
            renderCalendarGrid();
            renderSelectedDate();
        });
    });
}

function renderSelectedDate() {
    const key = dateKey(selectedDate);
    const dayTasks = tasksForDate(key);
    document.getElementById("selectedDateLabel").textContent =
        selectedDate.toLocaleDateString("en-IN", {
            weekday: "long",
            day: "numeric",
            month: "long",
            year: "numeric"
        });
    document.getElementById("dateSummary").textContent =
        `${dayTasks.assigned.length} assigned · ${dayTasks.completed.length} completed`;

    renderDateList("assignedList", dayTasks.assigned, "No assigned tasks.");
    renderDateList(
        "completedList",
        dayTasks.completed,
        "No tasks completed on this date."
    );
}

function renderDateList(elementId, tasks, emptyMessage) {
    const element = document.getElementById(elementId);
    if (!tasks.length) {
        element.innerHTML = `<p class="empty-date">${emptyMessage}</p>`;
        return;
    }

    element.innerHTML = tasks.map(task => `
        <article class="date-task">
            <button type="button"
                    onclick="window.location.href='/tasks/${task.id}'">
                ${escapeHTML(task.title)}
            </button>
            <span>${escapeHTML(task.priority)} · ${task.estimated_minutes} min</span>
        </article>
    `).join("");
}

async function loadCalendarTasks() {
    const status = document.getElementById("calendarStatus");
    status.textContent = "Loading tasks...";

    try {
        const response = await fetch(
            `/api/tasks/calendar?month=${monthKey(currentMonth)}`
        );
        const body = await response.json();
        if (!response.ok) {
            status.textContent = body.error || "Unable to load calendar.";
            return;
        }

        calendarTasks = body.tasks;
        status.textContent = "";
        renderCalendarGrid();
        renderSelectedDate();
    } catch (_error) {
        status.textContent = "Unable to load calendar tasks.";
    }
}

document.getElementById("previousMonth").addEventListener("click", () => {
    currentMonth.setMonth(currentMonth.getMonth() - 1);
    selectedDate = new Date(currentMonth);
    loadCalendarTasks();
});

document.getElementById("nextMonth").addEventListener("click", () => {
    currentMonth.setMonth(currentMonth.getMonth() + 1);
    selectedDate = new Date(currentMonth);
    loadCalendarTasks();
});

document.getElementById("todayButton").addEventListener("click", () => {
    selectedDate = new Date();
    selectedDate.setHours(0, 0, 0, 0);
    currentMonth = new Date(selectedDate);
    currentMonth.setDate(1);
    loadCalendarTasks();
});

loadCalendarTasks();
