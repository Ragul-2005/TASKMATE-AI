
let tasks = [];
let taskRequestInProgress = false;

function renderTasks() {
    const list = document.getElementById("taskList");
    const highPriorityTasks = tasks
        .filter(task => task.priority === "high" && !task.completed)
        .slice(0, 3);

    if (!highPriorityTasks.length) {
        list.innerHTML = `
            <div class="task-card">
                <div class="task-info">
                    <h3>No high-priority tasks</h3>
                    <p>You're clear for now. View all tasks for the full list.</p>
                </div>
            </div>`;
        updateStats();
        return;
    }

    list.innerHTML = highPriorityTasks.map((task) => `
        <div class="task-card ${task.completed ? "completed" : ""}">
            <input type="checkbox"
                ${task.completed ? "checked" : ""}
                onchange="toggleTask('${task.id}')"
                aria-label="Mark ${escapeHTML(task.title)} complete">

            <div class="task-info">
                <button class="task-open" type="button"
                        onclick="openTaskChat('${task.id}')">
                    ${escapeHTML(task.title)}
                </button>
                <div class="task-meta">
                    <span>${task.estimated_minutes} min</span>
                    <span class="priority-${task.priority}">
                        ${escapeHTML(task.priority)} priority
                    </span>
                    ${task.deadline ? `<span>Due ${escapeHTML(formatDeadline(task.deadline))}</span>` : ""}
                </div>
            </div>

            <div class="task-actions">
                <button class="task-action" type="button"
                        onclick="editTask('${task.id}')">Edit</button>
                <button class="task-action delete" type="button"
                        onclick="deleteTask('${task.id}')">Delete</button>
            </div>
        </div>
    `).join("");

    updateStats();
}

function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}

function formatDeadline(value) {
    const date = new Date(`${value}T00:00:00`);
    return date.toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short"
    });
}

async function toggleTask(taskId) {
    const task = tasks.find(item => String(item.id) === String(taskId));
    if (!task) return;
    await updateTask(taskId, {completed: !task.completed});
}

function updateStats() {
    const completed = tasks.filter(t => t.completed).length;

    document.getElementById("completedCount").textContent =
        completed;

    document.getElementById("remainingCount").textContent =
        tasks.length - completed;

    updateAchievements();
}

function updateAchievements() {
    const completed = tasks.filter(task => task.completed).length;
    const unlocked = {
        starter: tasks.length > 0,
        finisher: completed > 0,
        focus: focusStarted
    };
    let count = 0;

    document.querySelectorAll("[data-achievement]").forEach((achievement) => {
        const isUnlocked = unlocked[achievement.dataset.achievement];
        achievement.classList.toggle("unlocked", isUnlocked);
        achievement.querySelector(".achievement-state").textContent =
            isUnlocked ? "Unlocked" : "Locked";
        if (isUnlocked) count += 1;
    });

    const achievementCount = document.getElementById("achievementCount");
    if (achievementCount) achievementCount.textContent = `${count} / 3`;
}

function addTask() {
    openTaskDialog();
}

function openTaskChat(taskId) {
    window.location.href = `/tasks/${encodeURIComponent(taskId)}`;
}

function editTask(taskId) {
    const task = tasks.find(item => String(item.id) === String(taskId));
    if (!task) return;
    openTaskDialog(task);
}

async function deleteTask(taskId) {
    if (!window.confirm("Delete this task?")) return;

    const response = await taskRequest(`/api/tasks/${taskId}`, {
        method: "DELETE"
    });
    if (response.ok) {
        tasks = tasks.filter(task => String(task.id) !== String(taskId));
        renderTasks();
    }
}

function showAssistant() {
    const dialog = document.getElementById("aiDialog");
    if (dialog) dialog.showModal();
}

function showDecisionAssistant() {
    const dialog = document.getElementById("decisionDialog");
    if (dialog) {
        document.getElementById("decisionStatus").textContent = "";
        document.getElementById("decisionResult").hidden = true;
        recommendedTask = null;
        dialog.showModal();
    }
}

function startFocus(taskTitle = null) {
    const timer = document.getElementById("focusTimer");
    const status = document.getElementById("focusStatus");
    const button = document.getElementById("focusButton");

    if (!timer || !status || !button) return;
    if (taskTitle) focusTaskTitle = taskTitle;

    if (focusInterval) {
        clearInterval(focusInterval);
        focusInterval = null;
        status.textContent = "Focus session paused";
        button.textContent = "Resume Focus Session";
        return;
    }

    focusStarted = true;
    updateAchievements();

    if (focusSeconds <= 0) {
        focusSeconds = 25 * 60;
    }

    status.textContent = focusTaskTitle
        ? `Focusing on ${focusTaskTitle}`
        : "Focus session in progress";
    button.textContent = "Pause Focus Session";
    updateFocusTimer();

    focusInterval = setInterval(() => {
        focusSeconds -= 1;
        updateFocusTimer();

        if (focusSeconds <= 0) {
            clearInterval(focusInterval);
            focusInterval = null;
            status.textContent = focusTaskTitle
                ? `Focus session complete: ${focusTaskTitle}`
                : "Focus session complete";
            focusTaskTitle = null;
            button.textContent = "Start Another Session";
        }
    }, 1000);
}

let focusSeconds = 25 * 60;
let focusInterval = null;
let focusStarted = false;
let focusTaskTitle = null;

function updateFocusTimer() {
    const timer = document.getElementById("focusTimer");
    if (!timer) return;

    const minutes = Math.floor(focusSeconds / 60);
    const seconds = focusSeconds % 60;
    timer.textContent =
        `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

function navigate(page, element) {
    document.querySelectorAll(".nav-item")
        .forEach(item => item.classList.remove("active"));

    element.classList.add("active");

    if (page === "tasks") {
        document.querySelector(".tasks-section")
            .scrollIntoView({ behavior: "smooth" });
    } else {
        window.scrollTo({ top: 0, behavior: "smooth" });
    }
}

document.getElementById("currentDate").textContent =
    new Date().toLocaleDateString("en-IN", {
        weekday: "long",
        day: "numeric",
        month: "long"
    }).toUpperCase();

renderTasks();

async function loadTasks() {
    const response = await taskRequest("/api/tasks");
    if (!response.ok) return;
    tasks = await response.json();
    renderTasks();
}

function taskRequest(url, options = {}) {
    const csrfToken = document.querySelector('meta[name="csrf-token"]').content;
    return fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": csrfToken,
            ...(options.headers || {})
        }
    });
}

const taskDialog = document.getElementById("taskDialog");
const taskForm = document.getElementById("taskForm");
const taskDialogClose = document.getElementById("taskDialogClose");

function openTaskDialog(task = null) {
    taskForm.reset();
    document.getElementById("taskId").value = task ? task.id : "";
    document.getElementById("taskTitle").value = task ? task.title : "";
    document.getElementById("taskDeadline").value = task ? task.deadline || "" : "";
    document.getElementById("taskPriority").value = task ? task.priority : "medium";
    document.getElementById("taskEstimate").value =
        task ? task.estimated_minutes : 30;
    document.getElementById("taskDialogTitle").textContent =
        task ? "Edit task" : "Add task";
    document.getElementById("taskFormError").textContent = "";
    taskDialog.showModal();
}

if (taskDialog && taskForm && taskDialogClose) {
    taskDialogClose.addEventListener("click", () => taskDialog.close());
    taskDialog.addEventListener("click", (event) => {
        if (event.target === taskDialog) taskDialog.close();
    });

    taskForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (taskRequestInProgress) return;

        taskRequestInProgress = true;
        const taskId = document.getElementById("taskId").value;
        const payload = {
            title: document.getElementById("taskTitle").value,
            deadline: document.getElementById("taskDeadline").value || null,
            priority: document.getElementById("taskPriority").value,
            estimated_minutes: Number(document.getElementById("taskEstimate").value)
        };

        const response = await taskRequest(
            taskId ? `/api/tasks/${taskId}` : "/api/tasks",
            {
                method: taskId ? "PATCH" : "POST",
                body: JSON.stringify(payload)
            }
        );
        taskRequestInProgress = false;

        if (!response.ok) {
            const body = await response.json();
            document.getElementById("taskFormError").textContent =
                body.error || "Unable to save task.";
            return;
        }

        const savedTask = await response.json();
        if (taskId) {
            tasks = tasks.map(task =>
                String(task.id) === String(taskId) ? savedTask : task
            );
        } else {
            tasks.unshift(savedTask);
        }
        taskDialog.close();
        renderTasks();
    });
}

async function updateTask(taskId, fields) {
    const response = await taskRequest(`/api/tasks/${taskId}`, {
        method: "PATCH",
        body: JSON.stringify(fields)
    });
    if (!response.ok) return;
    const savedTask = await response.json();
    tasks = tasks.map(task =>
        String(task.id) === String(taskId) ? savedTask : task
    );
    renderTasks();
}

loadTasks();

const profileDialog = document.getElementById("profileDialog");
const profileButton = document.getElementById("profileButton");
const profileClose = document.getElementById("profileClose");
let streakActiveDates = [];
let streakMonth = new Date();
streakMonth.setDate(1);
streakMonth.setHours(0, 0, 0, 0);

function dateKey(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
}

function renderStreakCalendar() {
    const calendar = document.getElementById("streakCalendar");
    const monthTitle = document.getElementById("streakMonthTitle");
    if (!calendar || !monthTitle) return;

    monthTitle.textContent = streakMonth.toLocaleDateString("en-IN", {
        month: "long",
        year: "numeric"
    });

    const firstDay = new Date(
        streakMonth.getFullYear(),
        streakMonth.getMonth(),
        1
    );
    const gridStart = new Date(firstDay);
    gridStart.setDate(firstDay.getDate() - firstDay.getDay());
    const todayKey = dateKey(new Date());
    const cells = [];

    for (let index = 0; index < 42; index += 1) {
        const date = new Date(gridStart);
        date.setDate(gridStart.getDate() + index);
        const key = dateKey(date);
        const active = streakActiveDates.includes(key);
        const outside = date.getMonth() !== streakMonth.getMonth();
        cells.push(`
            <span class="streak-day ${active ? "active" : ""} ${
                key === todayKey ? "today" : ""
            } ${outside ? "outside" : ""}">
                ${date.getDate()}
            </span>
        `);
    }
    calendar.innerHTML = cells.join("");
}

async function loadStreakSummary() {
    try {
        const response = await taskRequest("/api/tasks/streak");
        if (!response.ok) return;
        const summary = await response.json();
        streakActiveDates = summary.active_dates;
        document.getElementById("currentStreak").textContent =
            summary.current_streak;
        document.getElementById("longestStreak").textContent =
            summary.longest_streak;
        document.getElementById("streakStatus").textContent =
            `${summary.current_streak} day streak`;
        renderStreakCalendar();
    } catch (_error) {
        document.getElementById("streakStatus").textContent =
            "Streak unavailable";
    }
}

if (profileDialog && profileButton && profileClose) {
    profileButton.addEventListener("click", () => {
        profileDialog.showModal();
        loadStreakSummary();
    });
    profileClose.addEventListener("click", () => profileDialog.close());
    profileDialog.addEventListener("click", (event) => {
        if (event.target === profileDialog) profileDialog.close();
    });
}

document.getElementById("streakPreviousMonth")
    .addEventListener("click", () => {
        streakMonth.setMonth(streakMonth.getMonth() - 1);
        renderStreakCalendar();
    });

document.getElementById("streakNextMonth")
    .addEventListener("click", () => {
        streakMonth.setMonth(streakMonth.getMonth() + 1);
        renderStreakCalendar();
    });

const aiDialog = document.getElementById("aiDialog");
const aiForm = document.getElementById("aiForm");
const aiDialogClose = document.getElementById("aiDialogClose");
let generatedPlan = null;
let mediaRecorder = null;
let recordedChunks = [];

function setVoiceStatus(message, isError = false) {
    const status = document.getElementById("voiceStatus");
    if (!status) return;
    status.textContent = message;
    status.style.color = isError ? "#ff8a9b" : "#aaa5bd";
}

async function toggleVoiceInput() {
    const button = document.getElementById("voiceButton");
    if (!button) return;

    if (mediaRecorder && mediaRecorder.state === "recording") {
        mediaRecorder.stop();
        button.classList.remove("recording");
        button.innerHTML = '<span aria-hidden="true">●</span> Processing...';
        button.disabled = true;
        return;
    }

    if (!navigator.mediaDevices || !window.MediaRecorder) {
        setVoiceStatus("Voice input is not supported by this browser.", true);
        return;
    }

    try {
        const stream = await navigator.mediaDevices.getUserMedia({audio: true});
        const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
            ? "audio/webm;codecs=opus"
            : "audio/webm";
        mediaRecorder = new MediaRecorder(stream, {mimeType});
        recordedChunks = [];

        mediaRecorder.addEventListener("dataavailable", (event) => {
            if (event.data.size > 0) recordedChunks.push(event.data);
        });

        mediaRecorder.addEventListener("stop", async () => {
            stream.getTracks().forEach(track => track.stop());
            const recording = new Blob(recordedChunks, {type: mimeType});
            await sendVoiceRecording(recording);
        });

        mediaRecorder.start();
        button.classList.add("recording");
        button.innerHTML = '<span aria-hidden="true">■</span> Stop recording';
        setVoiceStatus("Listening... tap stop when you finish.");
    } catch (_error) {
        setVoiceStatus("Microphone access was denied.", true);
    }
}

async function sendVoiceRecording(recording) {
    const button = document.getElementById("voiceButton");
    const languageCode = document.getElementById("voiceLanguage").value;
    const formData = new FormData();
    formData.append("audio", recording, "taskmate-recording.webm");
    formData.append("language_code", languageCode);

    try {
        const response = await fetch("/api/ai/transcribe", {
            method: "POST",
            headers: {
                "X-CSRF-Token": document.querySelector(
                    'meta[name="csrf-token"]'
                ).content
            },
            body: formData
        });
        const body = await response.json();
        if (!response.ok) {
            setVoiceStatus(body.error || "Unable to transcribe audio.", true);
            return;
        }

        document.getElementById("aiGoal").value = body.transcript;
        setVoiceStatus("Voice converted to text.");
    } catch (_error) {
        setVoiceStatus("Unable to reach Saaras.", true);
    } finally {
        button.disabled = false;
        button.classList.remove("recording");
        button.innerHTML = '<span aria-hidden="true">●</span> Start voice input';
    }
}

if (aiDialog && aiForm && aiDialogClose) {
    aiDialogClose.addEventListener("click", () => aiDialog.close());
    aiDialog.addEventListener("click", (event) => {
        if (event.target === aiDialog) aiDialog.close();
    });

    document.getElementById("voiceButton")
        .addEventListener("click", toggleVoiceInput);

    aiForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const goal = document.getElementById("aiGoal").value.trim();
        const status = document.getElementById("aiStatus");
        const submit = document.getElementById("aiSubmit");
        const planContainer = document.getElementById("aiPlan");

        if (!goal) {
            status.textContent = "Describe what you want to accomplish.";
            return;
        }

        submit.disabled = true;
        submit.textContent = "Generating...";
        status.textContent = "";
        planContainer.hidden = true;

        try {
            const response = await taskRequest("/api/ai/plan", {
                method: "POST",
                body: JSON.stringify({goal})
            });
            const body = await response.json();
            if (!response.ok) {
                status.textContent = body.error || "Unable to generate a plan.";
                return;
            }

            generatedPlan = body;
            document.getElementById("aiPlanSummary").textContent = body.summary;
            document.getElementById("aiPlanTasks").innerHTML =
                body.tasks.map(task => `
                    <div class="ai-plan-task">
                        <h4>${escapeHTML(task.title)}</h4>
                        <p>${escapeHTML(task.priority)} priority · ${task.estimated_minutes} min</p>
                    </div>
                `).join("");
            planContainer.hidden = false;
        } catch (_error) {
            status.textContent = "Unable to reach TASKMATE AI.";
        } finally {
            submit.disabled = false;
            submit.textContent = "Generate Task Plan";
        }
    });

    document.getElementById("aiAddPlan").addEventListener("click", async () => {
        if (!generatedPlan) return;
        const button = document.getElementById("aiAddPlan");
        button.disabled = true;
        button.textContent = "Adding...";

        for (const task of generatedPlan.tasks) {
            const response = await taskRequest("/api/tasks", {
                method: "POST",
                body: JSON.stringify(task)
            });
            if (!response.ok) {
                document.getElementById("aiStatus").textContent =
                    "A task could not be added.";
                break;
            }
        }

        await loadTasks();
        button.disabled = false;
        button.textContent = "Add Plan to My Tasks";
        aiDialog.close();
    });
}

const decisionDialog = document.getElementById("decisionDialog");
const decisionForm = document.getElementById("decisionForm");
const decisionDialogClose = document.getElementById("decisionDialogClose");
let recommendedTask = null;

if (decisionDialog && decisionForm && decisionDialogClose) {
    decisionDialogClose.addEventListener("click", () => decisionDialog.close());
    decisionDialog.addEventListener("click", (event) => {
        if (event.target === decisionDialog) decisionDialog.close();
    });

    decisionForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const status = document.getElementById("decisionStatus");
        const submit = document.getElementById("decisionSubmit");
        const result = document.getElementById("decisionResult");
        const focusButton = document.getElementById("decisionFocusButton");
        const minutes = Number(
            document.getElementById("decisionAvailableMinutes").value
        );

        status.textContent = "";
        result.hidden = true;
        focusButton.hidden = true;
        recommendedTask = null;
        submit.disabled = true;
        submit.textContent = "Asking Prism...";

        try {
            const response = await taskRequest("/api/ai/decide-next-task", {
                method: "POST",
                body: JSON.stringify({available_minutes: minutes})
            });
            const body = await response.json();
            if (!response.ok) {
                throw new Error(body.error || "Unable to decide the next task.");
            }

            recommendedTask = body.recommended_task;
            document.getElementById("decisionResultTitle").textContent =
                recommendedTask
                    ? recommendedTask.title
                    : "No task recommended for this focus block";
            document.getElementById("decisionExplanation").textContent =
                body.explanation;

            const options = document.getElementById("decisionOptions");
            options.replaceChildren();
            body.options.forEach((option) => {
                const row = document.createElement("div");
                row.className = `decision-option${option.selected ? " selected" : ""}`;

                const heading = document.createElement("div");
                heading.className = "decision-option-heading";
                const label = document.createElement("span");
                label.textContent = option.label;
                const probability = document.createElement("strong");
                probability.textContent =
                    `${Math.round(option.probability * 100)}%`;
                heading.append(label, probability);

                const track = document.createElement("div");
                track.className = "decision-option-track";
                track.setAttribute("aria-hidden", "true");
                const fill = document.createElement("div");
                fill.className = "decision-option-fill";
                fill.style.setProperty(
                    "--option-probability",
                    `${Math.max(0, Math.min(1, option.probability)) * 100}%`
                );
                track.append(fill);
                row.append(heading, track);
                options.append(row);
            });

            focusButton.hidden = !recommendedTask;
            result.hidden = false;
        } catch (error) {
            status.textContent = error instanceof Error
                ? error.message
                : "Unable to reach TASKMATE AI.";
        } finally {
            submit.disabled = false;
            submit.textContent = "Decide my next task";
        }
    });

    document.getElementById("decisionFocusButton")
        .addEventListener("click", () => {
            if (!recommendedTask) return;
            const taskTitle = recommendedTask.title;
            decisionDialog.close();
            startFocus(taskTitle);
            document.querySelector(".focus-card")?.scrollIntoView({
                behavior: "smooth"
            });
        });
}

const pageAction = new URLSearchParams(window.location.search).get("open");
if (pageAction === "ai" && aiDialog) {
    aiDialog.showModal();
} else if (pageAction === "focus") {
    document.querySelector(".focus-card")?.scrollIntoView({
        behavior: "smooth"
    });
}
