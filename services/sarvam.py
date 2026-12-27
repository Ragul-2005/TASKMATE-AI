import base64
import json
import os
import re
from datetime import date, datetime

from sarvamai import SarvamAI


SUPPORTED_LANGUAGES = {
    "en-IN": "English",
    "ta-IN": "Tamil",
    "hi-IN": "Hindi",
    "ml-IN": "Malayalam",
    "kn-IN": "Kannada",
    "te-IN": "Telugu",
}

TRANSLATION_LANGUAGES = {
    "en-IN": "English",
    "bn-IN": "Bengali",
    "gu-IN": "Gujarati",
    "hi-IN": "Hindi",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "mr-IN": "Marathi",
    "od-IN": "Odia",
    "pa-IN": "Punjabi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "as-IN": "Assamese",
    "brx-IN": "Bodo",
    "doi-IN": "Dogri",
    "kok-IN": "Konkani",
    "ks-IN": "Kashmiri",
    "mai-IN": "Maithili",
    "mni-IN": "Manipuri",
    "ne-IN": "Nepali",
    "sa-IN": "Sanskrit",
    "sat-IN": "Santali",
    "sd-IN": "Sindhi",
    "ur-IN": "Urdu",
}

TRANSLITERATION_LANGUAGES = {
    "en-IN": "English",
    "bn-IN": "Bengali",
    "gu-IN": "Gujarati",
    "hi-IN": "Hindi",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "mr-IN": "Marathi",
    "od-IN": "Odia",
    "pa-IN": "Punjabi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
}

SYSTEM_PROMPT = """
You are TASKMATE AI, an assistant that turns a user's goal into a practical
task plan. Return only valid JSON with this exact shape:
{
  "summary": "short plan summary",
  "tasks": [
    {
      "title": "specific action",
      "priority": "low|medium|high",
      "estimated_minutes": 30,
      "deadline": null
    }
  ]
}

Create 3-8 concrete, actionable tasks. Keep titles under 120 characters.
Use estimated_minutes from 5 to 480. Use a deadline only when the user's goal
contains an explicit date or duration; otherwise use null.
"""

TASK_CHAT_SYSTEM_PROMPT = """
You are TASKMATE AI, a personal productivity tutor.
Help the user understand and complete the selected task.
Use the task context supplied below. Be concise, practical, encouraging,
and specific. Explain steps clearly. Use the response language specified
by the system instruction. Do not invent information that is not in the
task context.
"""

GENERAL_CHAT_SYSTEM_PROMPT = """
You are TASKMATE AI, a helpful general-purpose assistant.
Answer clearly, accurately, and concisely. If a request needs current,
local, or private information that you do not have, say so and offer a
safe next step. Keep answers practical and friendly.
"""


class SarvamConfigurationError(RuntimeError):
    pass


class SarvamResponseError(RuntimeError):
    pass


def _extract_json(content):
    content = content.strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError as error:
                raise SarvamResponseError(
                    "Sarvam returned an invalid JSON response."
                ) from error
        raise SarvamResponseError("Sarvam returned an invalid JSON response.")


def _validate_plan(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("tasks"), list):
        raise SarvamResponseError("Sarvam returned an invalid task plan.")

    tasks = []
    for item in plan["tasks"][:8]:
        if not isinstance(item, dict):
            raise SarvamResponseError("Sarvam returned an invalid task.")

        title = str(item.get("title", "")).strip()
        priority = item.get("priority", "medium")
        try:
            estimated_minutes = int(item.get("estimated_minutes", 30))
        except (TypeError, ValueError):
            estimated_minutes = 30

        if not title or len(title) > 120:
            raise SarvamResponseError("Sarvam returned an invalid task title.")
        if priority not in {"low", "medium", "high"}:
            priority = "medium"
        if estimated_minutes < 5 or estimated_minutes > 480:
            estimated_minutes = 30

        deadline = item.get("deadline")
        if deadline is not None:
            try:
                date.fromisoformat(deadline)
            except (TypeError, ValueError):
                deadline = None

        tasks.append(
            {
                "title": title,
                "priority": priority,
                "estimated_minutes": estimated_minutes,
                "deadline": deadline,
            }
        )

    if not tasks:
        raise SarvamResponseError("Sarvam did not generate any tasks.")

    return {
        "summary": str(plan.get("summary", "Here is your task plan."))[:500],
        "tasks": tasks,
    }


def generate_task_plan(goal, client=None):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    response = client.chat.completions(
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": goal},
        ],
        model=os.environ.get("SARVAM_MODEL", "sarvam-105b"),
        temperature=0.2,
        reasoning_effort=None,
        max_tokens=1200,
        response_format={"type": "json_object"},
    )

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError) as error:
        raise SarvamResponseError(
            "Sarvam returned a malformed response."
        ) from error
    if not content:
        raise SarvamResponseError("Sarvam returned an empty response.")

    return _validate_plan(_extract_json(content))


def generate_task_chat(
    task,
    message,
    history=None,
    response_language="en-IN",
    client=None,
):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    json_safe_task = {
        key: value.isoformat() if isinstance(value, datetime) else value
        for key, value in task.items()
    }
    task_context = json.dumps(json_safe_task, ensure_ascii=False)
    language_name = SUPPORTED_LANGUAGES.get(response_language, "English")
    messages = [
        {
            "role": "system",
            "content": (
                f"{TASK_CHAT_SYSTEM_PROMPT}\n"
                f"Respond in {language_name} ({response_language})."
            ),
        },
        {
            "role": "system",
            "content": f"Selected task context: {task_context}",
        },
    ]

    for item in history or []:
        role = item.get("role")
        content = item.get("content", "")
        if role in {"user", "assistant"} and isinstance(content, str):
            messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": message})

    response = client.chat.completions(
        messages=messages,
        model=os.environ.get("SARVAM_MODEL", "sarvam-105b"),
        temperature=0.4,
        reasoning_effort=None,
        max_tokens=900,
    )

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError) as error:
        raise SarvamResponseError(
            "Sarvam returned a malformed response."
        ) from error

    if not content or not content.strip():
        raise SarvamResponseError("Sarvam returned an empty response.")

    return content.strip()


def generate_general_chat(
    message,
    history=None,
    response_language="en-IN",
    client=None,
):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    language_name = SUPPORTED_LANGUAGES.get(response_language, "English")
    messages = [
        {
            "role": "system",
            "content": (
                f"{GENERAL_CHAT_SYSTEM_PROMPT}\n"
                f"Respond in {language_name} ({response_language})."
            ),
        }
    ]
    for item in history or []:
        role = item.get("role")
        content = item.get("content", "")
        if role in {"user", "assistant"} and isinstance(content, str):
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})

    response = client.chat.completions(
        messages=messages,
        model=os.environ.get("SARVAM_MODEL", "sarvam-105b"),
        temperature=0.5,
        reasoning_effort=None,
        max_tokens=1200,
    )

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError) as error:
        raise SarvamResponseError(
            "Sarvam returned a malformed response."
        ) from error

    if not content or not content.strip():
        raise SarvamResponseError("Sarvam returned an empty response.")

    return content.strip()


def transcribe_audio(audio_bytes, language_code="unknown", client=None):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    if language_code not in {"unknown", *SUPPORTED_LANGUAGES}:
        raise SarvamResponseError("Choose a supported language.")

    response = client.speech_to_text.transcribe(
        file=("taskmate-recording.webm", audio_bytes, "audio/webm"),
        model="saaras:v4",
        mode="transcribe",
        language_code=language_code,
        input_audio_codec="webm",
    )

    transcript = getattr(response, "transcript", "")
    if not isinstance(transcript, str) or not transcript.strip():
        raise SarvamResponseError("Saaras returned an empty transcript.")

    return {
        "transcript": transcript.strip(),
        "language_code": getattr(response, "language_code", None),
    }


def dictate_audio(audio_bytes, language_code="auto", client=None):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if language_code not in {"auto", *SUPPORTED_LANGUAGES}:
        raise SarvamResponseError("Choose a supported language.")

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    response = client.dictate.transcribe(
        file=("taskmate-dictate.webm", audio_bytes, "audio/webm"),
        language_code=language_code,
        mode="transcribe",
        style={"preset": "clean"},
    )

    text = getattr(response, "text", "")
    transcript = getattr(response, "transcript", "")
    if not isinstance(text, str) or not text.strip():
        text = transcript
    if not isinstance(text, str) or not text.strip():
        raise SarvamResponseError("Dictate returned empty text.")

    return {
        "transcript": text.strip(),
        "raw_transcript": (
            transcript.strip() if isinstance(transcript, str) else ""
        ),
        "language_code": getattr(response, "language_code", None),
        "engine": "dictate",
    }


def synthesize_speech(text, language_code="en-IN", client=None):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if language_code not in SUPPORTED_LANGUAGES:
        raise SarvamResponseError("Choose a supported language.")
    if not isinstance(text, str) or not text.strip():
        raise SarvamResponseError("Speech text is required.")
    if len(text) > 2500:
        raise SarvamResponseError("Speech text must be 2500 characters or fewer.")

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    response = client.text_to_speech.convert(
        text=text.strip(),
        language_code=language_code,
        model="bulbul:v3",
        speaker="shubh",
        output_audio_codec="wav",
        enable_preprocessing=True,
    )

    audios = getattr(response, "audios", [])
    if not audios:
        raise SarvamResponseError("Bulbul returned empty audio.")

    try:
        audio_bytes = base64.b64decode(audios[0], validate=True)
    except (ValueError, TypeError) as error:
        raise SarvamResponseError("Bulbul returned invalid audio.") from error

    if not audio_bytes:
        raise SarvamResponseError("Bulbul returned empty audio.")

    return audio_bytes


def translate_text(
    text,
    source_language_code="auto",
    target_language_code="en-IN",
    client=None,
):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if not isinstance(text, str) or not text.strip():
        raise SarvamResponseError("Text to translate is required.")
    if len(text) > 2000:
        raise SarvamResponseError("Text must be 2000 characters or fewer.")

    supported = {"auto", *TRANSLATION_LANGUAGES}
    if source_language_code not in supported:
        raise SarvamResponseError("Choose a supported source language.")
    if target_language_code not in TRANSLATION_LANGUAGES:
        raise SarvamResponseError("Choose a supported target language.")

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    response = client.text.translate(
        input=text.strip(),
        source_language_code=source_language_code,
        target_language_code=target_language_code,
        model="sarvam-translate:v1",
        mode="formal",
    )

    translated_text = getattr(response, "translated_text", "")
    detected_source = getattr(response, "source_language_code", None)
    if not isinstance(translated_text, str) or not translated_text.strip():
        raise SarvamResponseError("Mayura returned empty translation.")

    return {
        "translated_text": translated_text.strip(),
        "source_language_code": detected_source or source_language_code,
        "target_language_code": target_language_code,
    }


def transliterate_text(
    text,
    source_language_code="en-IN",
    target_language_code="ta-IN",
    client=None,
):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if not isinstance(text, str) or not text.strip():
        raise SarvamResponseError("Text to transliterate is required.")
    if len(text) > 1000:
        raise SarvamResponseError("Text must be 1000 characters or fewer.")

    supported = set(TRANSLITERATION_LANGUAGES)
    if source_language_code not in supported:
        raise SarvamResponseError("Choose a supported source language.")
    if target_language_code not in supported:
        raise SarvamResponseError("Choose a supported target language.")

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    response = client.text.transliterate(
        input=text.strip(),
        source_language_code=source_language_code,
        target_language_code=target_language_code,
    )

    transliterated_text = getattr(response, "transliterated_text", "")
    if not isinstance(transliterated_text, str) or not transliterated_text.strip():
        raise SarvamResponseError("Mayura returned empty transliteration.")

    return {
        "transliterated_text": transliterated_text.strip(),
        "source_language_code": source_language_code,
        "target_language_code": target_language_code,
    }


def identify_text_language(text, client=None):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if not isinstance(text, str) or not text.strip():
        raise SarvamResponseError("Text to identify is required.")
    if len(text) > 1000:
        raise SarvamResponseError("Text must be 1000 characters or fewer.")

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    response = client.text.identify_language(input=text.strip())
    return {
        "language_code": getattr(response, "language_code", None),
        "script_code": getattr(response, "script_code", None),
    }
