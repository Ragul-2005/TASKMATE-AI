import hmac
import secrets
from datetime import date

from flask import Blueprint, jsonify, request, session

from auth import csrf_token
from database.models import (
    create_task,
    delete_task,
    get_tasks_for_user,
    update_task,
)


tasks_bp = Blueprint("tasks", __name__)
PRIORITIES = {"low", "medium", "high"}


@tasks_bp.before_request
def validate_task_csrf():
    if request.method in {"POST", "PATCH", "DELETE"}:
        submitted = request.headers.get("X-CSRF-Token", "")
        if not submitted or not hmac.compare_digest(submitted, csrf_token()):
            return jsonify({"error": "Invalid security token."}), 400
    return None


def _authenticated_user_id():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return user_id


def _guest_tasks():
    return session.get("guest_tasks", [])


def _save_guest_tasks(tasks):
    session["guest_tasks"] = tasks
    session.modified = True


def _validate_payload(payload, partial=False):
    errors = {}
    fields = {}

    if not partial or "title" in payload:
        title = payload.get("title", "").strip()
        if not title:
            errors["title"] = "Task title is required."
        elif len(title) > 120:
            errors["title"] = "Task title must be 120 characters or fewer."
        else:
            fields["title"] = title

    if not partial or "deadline" in payload:
        deadline = payload.get("deadline") or None
        if deadline:
            try:
                date.fromisoformat(deadline)
            except ValueError:
                errors["deadline"] = "Enter a valid deadline."
        fields["deadline"] = deadline

    if not partial or "priority" in payload:
        priority = payload.get("priority", "medium")
        if priority not in PRIORITIES:
            errors["priority"] = "Choose a valid priority."
        else:
            fields["priority"] = priority

    if not partial or "estimated_minutes" in payload:
        try:
            estimated_minutes = int(payload.get("estimated_minutes", 30))
        except (TypeError, ValueError):
            estimated_minutes = 0
        if estimated_minutes < 5 or estimated_minutes > 480:
            errors["estimated_minutes"] = "Estimate must be between 5 and 480 minutes."
        else:
            fields["estimated_minutes"] = estimated_minutes

    if "completed" in payload:
        completed = payload.get("completed")
        if isinstance(completed, bool):
            fields["completed"] = completed
        else:
            errors["completed"] = "Completed must be true or false."
    elif not partial:
        fields["completed"] = False

    return fields, errors


def _guest_task_response(task_id):
    for task in _guest_tasks():
        if task["id"] == task_id:
            return task
    return None


@tasks_bp.route("/api/tasks", methods=["GET", "POST"])
def task_collection():
    user_id = _authenticated_user_id()
    if not user_id and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    if request.method == "GET":
        if user_id:
            return jsonify(get_tasks_for_user(user_id))
        return jsonify(_guest_tasks())

    payload = request.get_json(silent=True) or {}
    fields, errors = _validate_payload(payload)
    if errors:
        return jsonify({"error": "Invalid task.", "fields": errors}), 400

    if user_id:
        task = create_task(
            user_id,
            fields["title"],
            fields["deadline"],
            fields["priority"],
            fields["estimated_minutes"],
        )
    else:
        task = {
            "id": f"guest-{secrets.token_hex(8)}",
            "title": fields["title"],
            "deadline": fields["deadline"],
            "priority": fields["priority"],
            "estimated_minutes": fields["estimated_minutes"],
            "completed": False,
        }
        guest_tasks = _guest_tasks()
        guest_tasks.append(task)
        _save_guest_tasks(guest_tasks)

    return jsonify(task), 201


@tasks_bp.route("/api/tasks/<task_id>", methods=["PATCH", "DELETE"])
def task_detail(task_id):
    user_id = _authenticated_user_id()
    if not user_id and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    if request.method == "DELETE":
        if user_id:
            deleted = delete_task(task_id, user_id)
        else:
            guest_tasks = _guest_tasks()
            remaining = [task for task in guest_tasks if task["id"] != task_id]
            deleted = len(remaining) != len(guest_tasks)
            _save_guest_tasks(remaining)

        if not deleted:
            return jsonify({"error": "Task not found."}), 404
        return jsonify({"deleted": True})

    payload = request.get_json(silent=True) or {}
    fields, errors = _validate_payload(payload, partial=True)
    if errors:
        return jsonify({"error": "Invalid task.", "fields": errors}), 400

    if user_id:
        task = update_task(task_id, user_id, fields)
    else:
        guest_tasks = _guest_tasks()
        task = None
        for index, guest_task in enumerate(guest_tasks):
            if guest_task["id"] == task_id:
                guest_tasks[index] = {**guest_task, **fields}
                task = guest_tasks[index]
                break
        _save_guest_tasks(guest_tasks)

    if task is None:
        return jsonify({"error": "Task not found."}), 404
    return jsonify(task)
