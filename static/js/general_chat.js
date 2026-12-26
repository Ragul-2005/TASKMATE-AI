const chatForm = document.getElementById("generalChatForm");
const chatInput = document.getElementById("generalChatInput");
const chatMessages = document.getElementById("chatMessages");
const chatError = document.getElementById("generalChatError");
const chatSubmit = document.getElementById("generalChatSubmit");

function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, (character) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function appendMessage(role, content) {
    const message = document.createElement("div");
    message.className = `message ${role}`;
    const paragraph = document.createElement("p");
    paragraph.innerHTML = escapeHTML(content);
    message.appendChild(paragraph);
    chatMessages.appendChild(message);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = chatInput.value.trim();
    if (!message) return;

    chatError.textContent = "";
    chatSubmit.disabled = true;
    chatSubmit.textContent = "...";
    appendMessage("user", message);
    chatInput.value = "";

    try {
        const response = await fetch("/api/ai/general", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": document.querySelector(
                    'meta[name="csrf-token"]'
                ).content
            },
            body: JSON.stringify({message})
        });
        const body = await response.json();
        if (!response.ok) {
            chatError.textContent = body.error || "Unable to answer.";
            return;
        }
        appendMessage("assistant", body.answer);
    } catch (_error) {
        chatError.textContent = "Unable to reach TASKMATE AI.";
    } finally {
        chatSubmit.disabled = false;
        chatSubmit.textContent = "Send";
    }
});
