import hmac
import secrets

from flask import (
    Blueprint,
    abort,
    jsonify,
    Response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from httpx import RequestError
from sarvamai.core.api_error import ApiError

from auth import csrf_token
from services.sarvam import (
    SarvamConfigurationError,
    SarvamResponseError,
    generate_task_chat,
    generate_task_plan,
    recommend_next_task,
    identify_text_language,
    dictate_audio,
    generate_general_chat,
    synthesize_speech,
    transcribe_audio,
    translate_text,
    transliterate_text,
    SUPPORTED_LANGUAGES,
)
from database.models import (
    append_chat_message,
    get_chat_history,
    get_task_by_id,
    get_tasks_for_user,
)


ai_bp = Blueprint("ai", __name__)


def _get_task(task_id):
    user_id = session.get("user_id")
    if user_id:
        return get_task_by_id(task_id, user_id)

    if session.get("is_guest"):
        for task in session.get("guest_tasks", []):
            if str(task["id"]) == str(task_id):
                return task
    return None


def _chat_history(task_id):
    session.pop("ai_chat_histories", None)
    return get_chat_history(
        _chat_owner_key(),
        f"task:{task_id}",
        limit=12,
    )


def _save_chat_history(task_id, history):
    for message in history[-2:]:
        append_chat_message(
            _chat_owner_key(),
            f"task:{task_id}",
            message["role"],
            message["content"],
        )


def _general_chat_history():
    session.pop("general_chat_history", None)
    return get_chat_history(
        _chat_owner_key(),
        "general",
        limit=20,
    )


def _save_general_chat_history(history):
    for message in history[-2:]:
        append_chat_message(
            _chat_owner_key(),
            "general",
            message["role"],
            message["content"],
        )


def _chat_owner_key():
    user_id = session.get("user_id")
    if user_id:
        return f"user:{user_id}"

    owner_key = session.get("chat_owner_key")
    if not owner_key:
        owner_key = secrets.token_urlsafe(18)
        session["chat_owner_key"] = owner_key
        session.modified = True
    return f"guest:{owner_key}"


@ai_bp.before_request
def validate_ai_csrf():
    if request.method == "POST":
        submitted = request.headers.get("X-CSRF-Token", "")
        if not submitted or not hmac.compare_digest(submitted, csrf_token()):
            return jsonify({"error": "Invalid security token."}), 400
    return None


@ai_bp.route("/api/ai/plan", methods=["POST"])
def create_plan():
    if not session.get("user_id") and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or {}
    goal = payload.get("goal", "")
    if not isinstance(goal, str):
        return jsonify({"error": "Goal must be text."}), 400
    goal = goal.strip()
    if not goal:
        return jsonify({"error": "Describe what you want to accomplish."}), 400
    if len(goal) > 1500:
        return jsonify({"error": "Goal must be 1500 characters or fewer."}), 400

    try:
        plan = generate_task_plan(goal)
    except SarvamConfigurationError as error:
        return jsonify({"error": str(error)}), 503
    except SarvamResponseError as error:
        return jsonify({"error": str(error)}), 502
    except ApiError as error:
        return jsonify(
            {"error": "Sarvam rejected the request.", "status": error.status_code}
        ), 502
    except RequestError:
        return jsonify({"error": "Could not reach Sarvam AI."}), 502

    return jsonify(plan)


@ai_bp.route("/api/ai/decide-next-task", methods=["POST"])
def decide_next_task():
    user_id = session.get("user_id")
    if not user_id and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Provide the available focus time."}), 400
    available_minutes = payload.get("available_minutes")
    if (
        isinstance(available_minutes, bool)
        or not isinstance(available_minutes, int)
        or not 5 <= available_minutes <= 480
    ):
        return jsonify(
            {"error": "Available time must be between 5 and 480 minutes."}
        ), 400

    tasks = (
        get_tasks_for_user(user_id)
        if user_id
        else session.get("guest_tasks", [])
    )
    pending_tasks = [task for task in tasks if not task.get("completed")]
    if not pending_tasks:
        return jsonify(
            {"error": "Add a pending task before asking Prism to choose."}
        ), 400
    if len(pending_tasks) > 254:
        return jsonify(
            {"error": "Prism can compare up to 254 pending tasks at a time."}
        ), 400

    try:
        decision = recommend_next_task(pending_tasks, available_minutes)
    except SarvamConfigurationError as error:
        return jsonify({"error": str(error)}), 503
    except SarvamResponseError as error:
        return jsonify({"error": str(error)}), 502
    except ApiError as error:
        return jsonify(
            {"error": "Sarvam rejected the request.", "status": error.status_code}
        ), 502
    except RequestError:
        return jsonify({"error": "Could not reach Sarvam AI."}), 502

    return jsonify(decision)


@ai_bp.route("/api/ai/translate", methods=["POST"])
def translate():
    if not session.get("user_id") and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or {}
    text = payload.get("text", "")
    source_language = payload.get("source_language_code", "auto")
    target_language = payload.get("target_language_code", "en-IN")
    action = payload.get("action", "translate")

    if action not in {"translate", "transliterate", "detect"}:
        return jsonify({"error": "Choose a supported translation action."}), 400

    try:
        if action == "detect":
            result = identify_text_language(text)
        elif action == "transliterate":
            result = transliterate_text(
                text,
                source_language,
                target_language,
            )
        else:
            result = translate_text(
                text,
                source_language,
                target_language,
            )
    except SarvamConfigurationError as error:
        return jsonify({"error": str(error)}), 503
    except SarvamResponseError as error:
        return jsonify({"error": str(error)}), 502
    except ApiError as error:
        return jsonify(
            {"error": "Mayura rejected the request.", "status": error.status_code}
        ), 502
    except RequestError:
        return jsonify({"error": "Could not reach Mayura."}), 502

    return jsonify(result)


@ai_bp.route("/ai")
def general_chat_page():
    if not session.get("user_id") and not session.get("is_guest"):
        return redirect(url_for("auth.login"))

    return render_template(
        "general_chat.html",
        chat_history=_general_chat_history(),
        csrf_token=csrf_token(),
    )


@ai_bp.route("/api/ai/general", methods=["POST"])
def general_chat():
    if not session.get("user_id") and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or {}
    message = payload.get("message", "")
    language_code = payload.get("language_code", "en-IN")
    if not isinstance(message, str) or not message.strip():
        return jsonify({"error": "Enter a question."}), 400
    message = message.strip()
    if len(message) > 1500:
        return jsonify({"error": "Question must be 1500 characters or fewer."}), 400
    if language_code not in SUPPORTED_LANGUAGES:
        return jsonify({"error": "Choose a supported language."}), 400

    history = _general_chat_history()
    try:
        answer = generate_general_chat(
            message,
            history,
            response_language=language_code,
        )
    except SarvamConfigurationError as error:
        return jsonify({"error": str(error)}), 503
    except SarvamResponseError as error:
        return jsonify({"error": str(error)}), 502
    except ApiError as error:
        return jsonify(
            {"error": "Sarvam rejected the request.", "status": error.status_code}
        ), 502
    except RequestError:
        return jsonify({"error": "Could not reach Sarvam AI."}), 502

    updated_history = history + [
        {"role": "user", "content": message},
        {"role": "assistant", "content": answer},
    ]
    _save_general_chat_history(updated_history)
    return jsonify({"answer": answer})


@ai_bp.route("/api/ai/transcribe", methods=["POST"])
def transcribe():
    if not session.get("user_id") and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    audio = request.files.get("audio")
    if audio is None:
        return jsonify({"error": "Audio recording is required."}), 400

    language_code = request.form.get("language_code", "unknown")
    if language_code not in {"unknown", *SUPPORTED_LANGUAGES}:
        return jsonify({"error": "Choose a supported language."}), 400

    audio_bytes = audio.read()
    if not audio_bytes:
        return jsonify({"error": "The audio recording is empty."}), 400
    if len(audio_bytes) > 10 * 1024 * 1024:
        return jsonify({"error": "Audio recording is too large."}), 400

    try:
        result = transcribe_audio(audio_bytes, language_code)
    except SarvamConfigurationError as error:
        return jsonify({"error": str(error)}), 503
    except SarvamResponseError as error:
        return jsonify({"error": str(error)}), 502
    except ApiError as error:
        return jsonify(
            {"error": "Saaras rejected the request.", "status": error.status_code}
        ), 502
    except RequestError:
        return jsonify({"error": "Could not reach Saaras."}), 502

    return jsonify(result)


@ai_bp.route("/api/ai/dictate", methods=["POST"])
def dictate():
    if not session.get("user_id") and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    audio = request.files.get("audio")
    if audio is None:
        return jsonify({"error": "Audio recording is required."}), 400

    language_code = request.form.get("language_code", "auto")
    if language_code not in {"auto", *SUPPORTED_LANGUAGES}:
        return jsonify({"error": "Choose a supported language."}), 400

    audio_bytes = audio.read()
    if not audio_bytes:
        return jsonify({"error": "The audio recording is empty."}), 400
    if len(audio_bytes) > 10 * 1024 * 1024:
        return jsonify({"error": "Audio recording is too large."}), 400

    try:
        result = dictate_audio(audio_bytes, language_code)
    except SarvamConfigurationError as error:
        return jsonify({"error": str(error)}), 503
    except SarvamResponseError as error:
        return jsonify({"error": str(error)}), 502
    except ApiError as error:
        return jsonify(
            {"error": "Dictate rejected the request.", "status": error.status_code}
        ), 502
    except RequestError:
        return jsonify({"error": "Could not reach Dictate."}), 502

    return jsonify(result)


@ai_bp.route("/api/ai/speak", methods=["POST"])
def speak():
    if not session.get("user_id") and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or {}
    text = payload.get("text", "")
    language_code = payload.get("language_code", "en-IN")

    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Text is required."}), 400
    if language_code not in SUPPORTED_LANGUAGES:
        return jsonify({"error": "Choose a supported language."}), 400

    try:
        audio = synthesize_speech(text, language_code)
    except SarvamConfigurationError as error:
        return jsonify({"error": str(error)}), 503
    except SarvamResponseError as error:
        return jsonify({"error": str(error)}), 502
    except ApiError as error:
        return jsonify(
            {"error": "Bulbul rejected the request.", "status": error.status_code}
        ), 502
    except RequestError:
        return jsonify({"error": "Could not reach Bulbul."}), 502

    return Response(audio, mimetype="audio/wav")


@ai_bp.route("/tasks/<task_id>")
def task_chat_page(task_id):
    if not session.get("user_id") and not session.get("is_guest"):
        return redirect(url_for("auth.login"))

    task = _get_task(task_id)
    if task is None:
        abort(404)

    return render_template(
        "task_chat.html",
        task=task,
        chat_history=_chat_history(task_id),
        csrf_token=csrf_token(),
    )


@ai_bp.route("/api/ai/chat", methods=["POST"])
def task_chat():
    if not session.get("user_id") and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or {}
    task_id = payload.get("task_id")
    message = payload.get("message", "")
    language_code = payload.get("language_code", "en-IN")

    if task_id is None:
        return jsonify({"error": "Task is required."}), 400
    if not isinstance(message, str) or not message.strip():
        return jsonify({"error": "Enter a question."}), 400
    message = message.strip()
    if len(message) > 1000:
        return jsonify({"error": "Question must be 1000 characters or fewer."}), 400
    if language_code not in SUPPORTED_LANGUAGES:
        return jsonify({"error": "Choose a supported language."}), 400

    task = _get_task(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404

    history = _chat_history(task_id)
    try:
        answer = generate_task_chat(
            task,
            message,
            history,
            response_language=language_code,
        )
    except SarvamConfigurationError as error:
        return jsonify({"error": str(error)}), 503
    except SarvamResponseError as error:
        return jsonify({"error": str(error)}), 502
    except ApiError as error:
        return jsonify(
            {"error": "Sarvam rejected the request.", "status": error.status_code}
        ), 502
    except RequestError:
        return jsonify({"error": "Could not reach Sarvam AI."}), 502

    updated_history = history + [
        {"role": "user", "content": message},
        {"role": "assistant", "content": answer},
    ]
    _save_chat_history(task_id, updated_history)
    return jsonify({"answer": answer})
