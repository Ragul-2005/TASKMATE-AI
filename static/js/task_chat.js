const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const chatMessages = document.getElementById("chatMessages");
const chatError = document.getElementById("chatError");
const chatSubmit = document.getElementById("chatSubmit");
const taskId = document.getElementById("taskId").value;
const chatVoiceButton = document.getElementById("chatVoiceButton");
const chatVoiceStatus = document.getElementById("chatVoiceStatus");
const chatSpeechButton = document.getElementById("chatSpeechButton");
const chatSpeechLanguage = document.getElementById("chatSpeechLanguage");
let latestAssistantAnswer = "";
let chatMediaRecorder = null;
let chatRecordedChunks = [];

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

function setVoiceStatus(message, isError = false) {
    chatVoiceStatus.textContent = message;
    chatVoiceStatus.style.color = isError ? "#ff8a9b" : "#aaa5bd";
}

async function toggleChatVoiceInput() {
    if (chatMediaRecorder && chatMediaRecorder.state === "recording") {
        chatMediaRecorder.stop();
        chatVoiceButton.classList.remove("recording");
        chatVoiceButton.innerHTML =
            '<span aria-hidden="true">●</span> Processing...';
        chatVoiceButton.disabled = true;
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
        chatMediaRecorder = new MediaRecorder(stream, {mimeType});
        chatRecordedChunks = [];

        chatMediaRecorder.addEventListener("dataavailable", (event) => {
            if (event.data.size > 0) chatRecordedChunks.push(event.data);
        });

        chatMediaRecorder.addEventListener("stop", async () => {
            stream.getTracks().forEach(track => track.stop());
            const recording = new Blob(chatRecordedChunks, {type: mimeType});
            await transcribeChatRecording(recording);
        });

        chatMediaRecorder.start();
        chatVoiceButton.classList.add("recording");
        chatVoiceButton.innerHTML =
            '<span aria-hidden="true">■</span> Stop recording';
        setVoiceStatus("Listening... tap stop when you finish.");
    } catch (_error) {
        setVoiceStatus("Microphone access was denied.", true);
    }
}

async function transcribeChatRecording(recording) {
    const formData = new FormData();
    formData.append("audio", recording, "taskmate-chat-recording.webm");
    formData.append(
        "language_code",
        document.getElementById("chatVoiceLanguage").value
    );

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

        chatInput.value = body.transcript;
        chatInput.focus();
        setVoiceStatus("Voice converted to text. Tap Send to ask.");
    } catch (_error) {
        setVoiceStatus("Unable to reach Saaras.", true);
    } finally {
        chatVoiceButton.disabled = false;
        chatVoiceButton.classList.remove("recording");
        chatVoiceButton.innerHTML =
            '<span aria-hidden="true">●</span> Start voice input';
    }
}

chatVoiceButton.addEventListener("click", toggleChatVoiceInput);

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
        const response = await fetch("/api/ai/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": document.querySelector(
                    'meta[name="csrf-token"]'
                ).content
            },
            body: JSON.stringify({
                task_id: taskId,
                message
            })
        });
        const body = await response.json();
        if (!response.ok) {
            chatError.textContent = body.error || "Unable to answer.";
            return;
        }
        appendMessage("assistant", body.answer);
        latestAssistantAnswer = body.answer;
        chatSpeechButton.disabled = false;
    } catch (_error) {
        chatError.textContent = "Unable to reach TASKMATE AI.";
    } finally {
        chatSubmit.disabled = false;
        chatSubmit.textContent = "Send";
    }
});

chatSpeechButton.addEventListener("click", async () => {
    if (!latestAssistantAnswer) return;

    chatSpeechButton.disabled = true;
    chatSpeechButton.textContent = "Generating speech...";

    try {
        const response = await fetch("/api/ai/speak", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": document.querySelector(
                    'meta[name="csrf-token"]'
                ).content
            },
            body: JSON.stringify({
                text: latestAssistantAnswer,
                language_code: chatSpeechLanguage.value
            })
        });

        if (!response.ok) {
            const body = await response.json();
            chatError.textContent = body.error || "Unable to generate speech.";
            return;
        }

        const audioBlob = await response.blob();
        const audioUrl = URL.createObjectURL(audioBlob);
        const audio = new Audio(audioUrl);
        audio.addEventListener("ended", () => URL.revokeObjectURL(audioUrl));
        await audio.play();
    } catch (_error) {
        chatError.textContent = "Unable to play spoken response.";
    } finally {
        chatSpeechButton.disabled = false;
        chatSpeechButton.innerHTML =
            '<span aria-hidden="true">🔊</span> Speak latest answer';
    }
});
