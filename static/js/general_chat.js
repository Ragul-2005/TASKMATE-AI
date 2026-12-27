const chatForm = document.getElementById("generalChatForm");
const chatInput = document.getElementById("generalChatInput");
const chatMessages = document.getElementById("chatMessages");
const chatError = document.getElementById("generalChatError");
const chatSubmit = document.getElementById("generalChatSubmit");
const voiceButton = document.getElementById("generalVoiceButton");
const dictateButton = document.getElementById("generalDictateButton");
const voiceStatus = document.getElementById("generalVoiceStatus");
const voiceLanguage = document.getElementById("generalVoiceLanguage");
let mediaRecorder = null;
let recordedChunks = [];
let recordingMode = "saaras";
let detectedLanguage = "en-IN";
let dictateTimeout = null;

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
    voiceStatus.textContent = message;
    voiceStatus.style.color = isError ? "#ff8a9b" : "#aaa5bd";
}

async function toggleVoiceInput() {
    if (mediaRecorder && mediaRecorder.state === "recording") {
        mediaRecorder.stop();
        voiceButton.classList.remove("recording");
        voiceButton.innerHTML =
            '<span aria-hidden="true">●</span> Processing...';
        voiceButton.disabled = true;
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
            await transcribeRecording(
                new Blob(recordedChunks, {type: mimeType})
            );
        });

        mediaRecorder.start();
        recordingMode = "saaras";
        voiceButton.classList.add("recording");
        voiceButton.innerHTML =
            '<span aria-hidden="true">■</span> Stop recording';
        setVoiceStatus("Listening... tap stop when you finish.");
    } catch (_error) {
        setVoiceStatus("Microphone access was denied.", true);
    }
}

async function toggleDictation() {
    if (mediaRecorder && mediaRecorder.state === "recording") {
        mediaRecorder.stop();
        clearTimeout(dictateTimeout);
        dictateButton.classList.remove("recording");
        dictateButton.innerHTML =
            '<span aria-hidden="true">✎</span> Processing...';
        dictateButton.disabled = true;
        return;
    }

    if (!navigator.mediaDevices || !window.MediaRecorder) {
        setVoiceStatus("Dictation is not supported by this browser.", true);
        return;
    }

    try {
        const stream = await navigator.mediaDevices.getUserMedia({audio: true});
        const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
            ? "audio/webm;codecs=opus"
            : "audio/webm";
        mediaRecorder = new MediaRecorder(stream, {mimeType});
        recordedChunks = [];
        recordingMode = "dictate";

        mediaRecorder.addEventListener("dataavailable", (event) => {
            if (event.data.size > 0) recordedChunks.push(event.data);
        });

        mediaRecorder.addEventListener("stop", async () => {
            stream.getTracks().forEach(track => track.stop());
            await transcribeRecording(
                new Blob(recordedChunks, {type: mimeType})
            );
        });

        mediaRecorder.start();
        dictateButton.classList.add("recording");
        dictateButton.innerHTML =
            '<span aria-hidden="true">■</span> Stop dictation';
        setVoiceStatus("Dictating... tap stop when you finish.");
        dictateTimeout = setTimeout(() => {
            if (mediaRecorder && mediaRecorder.state === "recording") {
                mediaRecorder.stop();
            }
        }, 30000);
    } catch (_error) {
        setVoiceStatus("Microphone access was denied.", true);
    }
}

async function transcribeRecording(recording) {
    const formData = new FormData();
    formData.append("audio", recording, "taskmate-general-recording.webm");
    formData.append("language_code", voiceLanguage.value);

    try {
        const endpoint = recordingMode === "dictate"
            ? "/api/ai/dictate"
            : "/api/ai/transcribe";
        const response = await fetch(endpoint, {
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
        detectedLanguage = body.language_code || voiceLanguage.value;
        if (detectedLanguage === "unknown") detectedLanguage = "en-IN";
        setVoiceStatus("Voice converted to text. Tap Send to ask.");
    } catch (_error) {
        setVoiceStatus("Unable to reach Saaras.", true);
    } finally {
        voiceButton.disabled = false;
        dictateButton.disabled = false;
        voiceButton.classList.remove("recording");
        dictateButton.classList.remove("recording");
        voiceButton.innerHTML =
            '<span aria-hidden="true">●</span> Start voice input';
    }
}

voiceButton.addEventListener("click", toggleVoiceInput);
dictateButton.addEventListener("click", toggleDictation);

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
            body: JSON.stringify({
                message,
                language_code: detectedLanguage
            })
        });
        const body = await response.json();
        if (!response.ok) {
            chatError.textContent = body.error || "Unable to answer.";
            return;
        }
        appendMessage("assistant", body.answer);
        await speakAssistantAnswer(body.answer);
    } catch (_error) {
        chatError.textContent = "Unable to reach TASKMATE AI.";
    } finally {
        chatSubmit.disabled = false;
        chatSubmit.textContent = "Send";
    }
});

async function speakAssistantAnswer(text) {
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
                text,
                language_code: detectedLanguage
            })
        });
        if (!response.ok) return;

        const audioUrl = URL.createObjectURL(await response.blob());
        const audio = new Audio(audioUrl);
        audio.addEventListener("ended", () => URL.revokeObjectURL(audioUrl));
        await audio.play();
    } catch (_error) {
        chatError.textContent = "Unable to play spoken response.";
    }
}
