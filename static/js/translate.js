let currentAction = "translate";

const sourceText = document.getElementById("sourceText");
const resultText = document.getElementById("resultText");
const sourceLanguage = document.getElementById("sourceLanguage");
const targetLanguage = document.getElementById("targetLanguage");
const translationError = document.getElementById("translationError");
const translateButton = document.getElementById("translateButton");
const transliterationLanguages = new Set([
    "en-IN", "bn-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN",
    "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"
]);

function updateAction(action) {
    currentAction = action;
    document.querySelectorAll("[data-action]").forEach((button) => {
        button.classList.toggle("active", button.dataset.action === action);
    });

    const labels = {
        translate: "Translate",
        transliterate: "Transliterate",
        detect: "Detect language"
    };
    translateButton.textContent = labels[action];
    sourceLanguage.disabled = action === "detect";
    targetLanguage.disabled = action === "detect";
    const isTransliteration = action === "transliterate";
    [...sourceLanguage.options].forEach((option) => {
        option.disabled =
            isTransliteration &&
            option.value !== "auto" &&
            !transliterationLanguages.has(option.value);
    });
    [...targetLanguage.options].forEach((option) => {
        option.disabled =
            isTransliteration &&
            !transliterationLanguages.has(option.value);
    });
    if (isTransliteration && sourceLanguage.value === "auto") {
        sourceLanguage.value = "en-IN";
    }
    if (
        isTransliteration &&
        !transliterationLanguages.has(targetLanguage.value)
    ) {
        targetLanguage.value = "en-IN";
    }
    translationError.textContent = "";
}

document.querySelectorAll("[data-action]").forEach((button) => {
    button.addEventListener("click", () => updateAction(button.dataset.action));
});

sourceText.addEventListener("input", () => {
    document.getElementById("sourceCount").textContent =
        `${sourceText.value.length} / ${currentAction === "detect" ? 1000 : 2000}`;
});

document.getElementById("clearText").addEventListener("click", () => {
    sourceText.value = "";
    resultText.value = "";
    document.getElementById("detectedLanguage").textContent = "";
    document.getElementById("sourceCount").textContent = "0 / 2000";
    sourceText.focus();
});

document.getElementById("copyResult").addEventListener("click", async () => {
    if (!resultText.value) return;
    await navigator.clipboard.writeText(resultText.value);
});

document.getElementById("swapLanguages").addEventListener("click", () => {
    if (sourceLanguage.value === "auto") return;
    const previousSource = sourceLanguage.value;
    sourceLanguage.value = targetLanguage.value;
    targetLanguage.value = previousSource;
    sourceText.value = resultText.value;
    resultText.value = "";
});

translateButton.addEventListener("click", async () => {
    const text = sourceText.value.trim();
    if (!text) {
        translationError.textContent = "Enter text to process.";
        return;
    }

    translationError.textContent = "";
    translateButton.disabled = true;
    translateButton.textContent = "Processing...";
    resultText.value = "";
    document.getElementById("detectedLanguage").textContent = "";

    try {
        const response = await fetch("/api/ai/translate", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": document.querySelector(
                    'meta[name="csrf-token"]'
                ).content
            },
            body: JSON.stringify({
                text,
                source_language_code: sourceLanguage.value,
                target_language_code: targetLanguage.value,
                action: currentAction
            })
        });
        const body = await response.json();
        if (!response.ok) {
            translationError.textContent =
                body.error || "Unable to process text.";
            return;
        }

        if (currentAction === "detect") {
            const language = body.language_code || "Unknown";
            const script = body.script_code || "";
            resultText.value = language;
            document.getElementById("detectedLanguage").textContent =
                script ? `Script: ${script}` : "";
        } else if (currentAction === "transliterate") {
            resultText.value = body.transliterated_text;
        } else {
            resultText.value = body.translated_text;
            document.getElementById("detectedLanguage").textContent =
                body.source_language_code
                    ? `Detected source: ${body.source_language_code}`
                    : "";
        }
    } catch (_error) {
        translationError.textContent = "Unable to reach Mayura.";
    } finally {
        translateButton.disabled = false;
        updateAction(currentAction);
    }
});
