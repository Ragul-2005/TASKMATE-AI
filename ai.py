import hmac

from flask import Blueprint, jsonify, request, session
from httpx import RequestError
from sarvamai.core.api_error import ApiError

from auth import csrf_token
from services.sarvam import (
    SarvamConfigurationError,
    SarvamResponseError,
    generate_task_plan,
)


ai_bp = Blueprint("ai", __name__)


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
