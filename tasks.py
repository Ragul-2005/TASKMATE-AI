import hmac
import secrets
from datetime import date, datetime, timezone

from flask import Blueprint, jsonify, request, session

from auth import csrf_token
from database.models import (
    create_task,
    delete_task,
    get_tasks_for_user,
    update_task,
)
from services.rescheduling import build_reschedule_plan
from services.streak import build_streak_summary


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


def _validate_reschedule_payload(payload):
    errors = {}
    try:
        available_minutes = int(payload.get("available_minutes_per_day", 120))
    except (TypeError, ValueError):
        available_minutes = 0
    if available_minutes < 30 or available_minutes > 720:
        errors["available_minutes_per_day"] = (
            "Available time must be between 30 and 720 minutes."
        )

    try:
        horizon_days = int(payload.get("horizon_days", 7))
    except (TypeError, ValueError):
        horizon_days = 0
    if horizon_days < 1 or horizon_days > 14:
        errors["horizon_days"] = "Horizon must be between 1 and 14 days."

    return available_minutes, horizon_days, errors


def _task_list_for_session(user_id):
    if user_id:
        return get_tasks_for_user(user_id)
    return _guest_tasks()


def _reschedule_plan_for_session(user_id, payload):
    available_minutes, horizon_days, errors = _validate_reschedule_payload(payload)
    if errors:
        return None, errors

    plan = build_reschedule_plan(
        _task_list_for_session(user_id),
        available_minutes,
        horizon_days,
    )
    return plan, errors


def _guest_task_response(task_id):
    for task in _guest_tasks():
        if task["id"] == task_id:
            return task
    return None


def _normalize_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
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


@tasks_bp.route("/api/tasks/calendar", methods=["GET"])
def calendar_tasks():
    user_id = _authenticated_user_id()
    if not user_id and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    month = request.args.get("month", "")
    try:
        month_date = date.fromisoformat(f"{month}-01")
    except ValueError:
        return jsonify({"error": "Use a YYYY-MM month."}), 400

    calendar_items = []
    for task in _task_list_for_session(user_id):
        deadline = _normalize_date(task.get("deadline"))
        completed_at = _normalize_date(task.get("completed_at"))
        if (
            deadline
            and deadline.year == month_date.year
            and deadline.month == month_date.month
        ) or (
            completed_at
            and completed_at.year == month_date.year
            and completed_at.month == month_date.month
        ):
            calendar_items.append(task)

    return jsonify({"month": month, "tasks": calendar_items})


@tasks_bp.route("/api/tasks/streak", methods=["GET"])
def task_streak():
    user_id = _authenticated_user_id()
    if not user_id and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    return jsonify(build_streak_summary(_task_list_for_session(user_id)))


@tasks_bp.route("/api/tasks/reschedule/proposal", methods=["POST"])
def reschedule_proposal():
    user_id = _authenticated_user_id()
    if not user_id and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or {}
    plan, errors = _reschedule_plan_for_session(user_id, payload)
    if errors:
        return jsonify({"error": "Invalid reschedule.", "fields": errors}), 400
    return jsonify(plan)


@tasks_bp.route("/api/tasks/reschedule/apply", methods=["POST"])
def apply_reschedule():
    user_id = _authenticated_user_id()
    if not user_id and not session.get("is_guest"):
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or {}
    plan, errors = _reschedule_plan_for_session(user_id, payload)
    if errors:
        return jsonify({"error": "Invalid reschedule.", "fields": errors}), 400

    updated = 0
    for proposal in plan["proposals"]:
        suggested_deadline = proposal["suggested_deadline"]
        if user_id:
            task = update_task(
                proposal["id"],
                user_id,
                {"deadline": suggested_deadline},
            )
            if task is not None:
                updated += 1
        else:
            guest_tasks = _guest_tasks()
            for index, task in enumerate(guest_tasks):
                if str(task["id"]) == str(proposal["id"]):
                    guest_tasks[index] = {
                        **task,
                        "deadline": suggested_deadline,
                    }
                    updated += 1
                    break
            _save_guest_tasks(guest_tasks)

    return jsonify({"updated": updated, "plan": plan})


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
                updated_task = {**guest_task, **fields}
                if "completed" in fields:
                    updated_task["completed_at"] = (
                        datetime.now(timezone.utc).isoformat()
                        if fields["completed"]
                        else None
                    )
                guest_tasks[index] = updated_task
                task = guest_tasks[index]
                break
        _save_guest_tasks(guest_tasks)

    if task is None:
        return jsonify({"error": "Task not found."}), 404
    return jsonify(task)
