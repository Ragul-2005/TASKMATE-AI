let tasks = [];

const pendingList = document.getElementById("pendingList");
const completedList = document.getElementById("completedList");
const taskDialog = document.getElementById("taskDialog");
const taskForm = document.getElementById("taskForm");

function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, (character) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function formatDeadline(value) {
    if (!value) return "";
    return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short"
    });
}

function isOverdue(task) {
    if (!task.deadline || task.completed) return false;
    const deadline = new Date(`${task.deadline}T00:00:00`);
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return deadline < today;
}

function taskCard(task) {
    return `
        <article class="task-card ${task.completed ? "completed" : ""} ${isOverdue(task) ? "overdue" : ""}">
            <input class="task-check" type="checkbox"
                   ${task.completed ? "checked" : ""}
                   onchange="toggleTask('${task.id}')"
                   aria-label="Mark ${escapeHTML(task.title)} complete">
            <div class="task-info">
                <button class="task-title" type="button"
                        onclick="openTask('${task.id}')">
                    ${escapeHTML(task.title)}
                </button>
                <div class="task-meta">
                    <span>${task.estimated_minutes} min</span>
                    <span class="priority-${task.priority}">
                        ${escapeHTML(task.priority)} priority
                    </span>
                    ${task.deadline ? `<span>Due ${escapeHTML(formatDeadline(task.deadline))}</span>` : ""}
                    ${isOverdue(task) ? '<span class="overdue-badge">Overdue</span>' : ""}
                </div>
            </div>
            <div class="task-actions">
                <button class="task-action" type="button"
                        onclick="editTask('${task.id}')">Edit</button>
                <button class="task-action delete" type="button"
                        onclick="deleteTask('${task.id}')">Delete</button>
            </div>
        </article>`;
}

function renderTasks() {
    const priorityRank = {high: 0, medium: 1, low: 2};
    const sortByPriority = (first, second) =>
        priorityRank[first.priority] - priorityRank[second.priority];
    const pending = tasks
        .filter(task => !task.completed)
        .sort(sortByPriority);
    const completed = tasks
        .filter(task => task.completed)
        .sort(sortByPriority);

    pendingList.innerHTML = pending.length
        ? pending.map(taskCard).join("")
        : '<p class="empty-state">No pending tasks. Add one or enjoy your progress.</p>';
    completedList.innerHTML = completed.length
        ? completed.map(taskCard).join("")
        : '<p class="empty-state">Completed tasks will appear here.</p>';

    document.getElementById("pendingCount").textContent = pending.length;
    document.getElementById("completedCount").textContent = completed.length;
    document.getElementById("pendingLabel").textContent =
        `${pending.length} ${pending.length === 1 ? "task" : "tasks"}`;
    document.getElementById("completedLabel").textContent =
        `${completed.length} ${completed.length === 1 ? "task" : "tasks"}`;
}

function request(url, options = {}) {
    return fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": document.querySelector(
                'meta[name="csrf-token"]'
            ).content,
            ...(options.headers || {})
        }
    });
}

const rescheduleDialog = document.getElementById("rescheduleDialog");
const rescheduleForm = document.getElementById("rescheduleForm");
let latestReschedulePlan = null;

function rescheduleInputs() {
    return {
        available_minutes_per_day:
            Number(document.getElementById("availableMinutes").value),
        horizon_days: Number(document.getElementById("horizonDays").value)
    };
}

function renderReschedulePlan(plan) {
    latestReschedulePlan = plan;
    document.getElementById("rescheduleSummary").textContent = plan.summary;
    document.getElementById("rescheduleProposals").innerHTML =
        plan.proposals.map(proposal => `
            <article class="reschedule-proposal">
                <h4>${escapeHTML(proposal.title)}</h4>
                <p>
                    ${escapeHTML(proposal.priority)} priority ·
                    ${proposal.estimated_minutes} min ·
                    Suggested deadline ${escapeHTML(formatDeadline(proposal.suggested_deadline))}
                </p>
            </article>
        `).join("");

    const unscheduled = document.getElementById("rescheduleUnscheduled");
    unscheduled.textContent = plan.unscheduled.length
        ? `${plan.unscheduled.length} task(s) cannot fit in this horizon.`
        : "";
    document.getElementById("applyReschedule").disabled =
        plan.proposals.length === 0;
    document.getElementById("rescheduleResult").hidden = false;
}

async function loadTasks() {
    const response = await request("/api/tasks");
    if (!response.ok) return;
    tasks = await response.json();
    renderTasks();
}

function openTask(taskId) {
    window.location.href = `/tasks/${encodeURIComponent(taskId)}`;
}

function openDialog(task = null) {
    taskForm.reset();
    document.getElementById("taskId").value = task ? task.id : "";
    document.getElementById("taskTitle").value = task ? task.title : "";
    document.getElementById("taskDeadline").value = task ? task.deadline || "" : "";
    document.getElementById("taskPriority").value = task ? task.priority : "medium";
    document.getElementById("taskEstimate").value =
        task ? task.estimated_minutes : 30;
    document.getElementById("taskDialogTitle").textContent =
        task ? "Edit task" : "Add task";
    document.getElementById("formError").textContent = "";
    taskDialog.showModal();
}

function editTask(taskId) {
    const task = tasks.find(item => String(item.id) === String(taskId));
    if (task) openDialog(task);
}

async function toggleTask(taskId) {
    const task = tasks.find(item => String(item.id) === String(taskId));
    if (!task) return;
    const response = await request(`/api/tasks/${taskId}`, {
        method: "PATCH",
        body: JSON.stringify({completed: !task.completed})
    });
    if (!response.ok) return;
    const updated = await response.json();
    tasks = tasks.map(item =>
        String(item.id) === String(taskId) ? updated : item
    );
    renderTasks();
}

async function deleteTask(taskId) {
    if (!window.confirm("Delete this task?")) return;
    const response = await request(`/api/tasks/${taskId}`, {
        method: "DELETE"
    });
    if (!response.ok) return;
    tasks = tasks.filter(task => String(task.id) !== String(taskId));
    renderTasks();
}

document.getElementById("addTaskButton").addEventListener("click", () => openDialog());
document.getElementById("rescheduleButton")
    .addEventListener("click", () => rescheduleDialog.showModal());
document.getElementById("rescheduleClose")
    .addEventListener("click", () => rescheduleDialog.close());
rescheduleDialog.addEventListener("click", (event) => {
    if (event.target === rescheduleDialog) rescheduleDialog.close();
});

rescheduleForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const error = document.getElementById("rescheduleError");
    error.textContent = "";
    const response = await request("/api/tasks/reschedule/proposal", {
        method: "POST",
        body: JSON.stringify(rescheduleInputs())
    });
    const body = await response.json();
    if (!response.ok) {
        error.textContent = body.error || "Unable to create proposal.";
        return;
    }
    renderReschedulePlan(body);
});

document.getElementById("applyReschedule")
    .addEventListener("click", async () => {
        if (!latestReschedulePlan) return;
        const response = await request("/api/tasks/reschedule/apply", {
            method: "POST",
            body: JSON.stringify(rescheduleInputs())
        });
        if (!response.ok) {
            document.getElementById("rescheduleError").textContent =
                "Unable to apply reschedule.";
            return;
        }
        await loadTasks();
        rescheduleDialog.close();
    });
document.getElementById("dialogClose").addEventListener("click", () => taskDialog.close());
taskDialog.addEventListener("click", (event) => {
    if (event.target === taskDialog) taskDialog.close();
});

taskForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const taskId = document.getElementById("taskId").value;
    const payload = {
        title: document.getElementById("taskTitle").value,
        deadline: document.getElementById("taskDeadline").value || null,
        priority: document.getElementById("taskPriority").value,
        estimated_minutes: Number(document.getElementById("taskEstimate").value)
    };

    const response = await request(
        taskId ? `/api/tasks/${taskId}` : "/api/tasks",
        {
            method: taskId ? "PATCH" : "POST",
            body: JSON.stringify(payload)
        }
    );
    if (!response.ok) {
        const body = await response.json();
        document.getElementById("formError").textContent =
            body.error || "Unable to save task.";
        return;
    }

    const savedTask = await response.json();
    tasks = taskId
        ? tasks.map(task => String(task.id) === String(taskId) ? savedTask : task)
        : [savedTask, ...tasks];
    taskDialog.close();
    renderTasks();
});

loadTasks();
