import hmac
import re

from flask import Blueprint, jsonify, request, session

from auth import csrf_token
from database.db import IntegrityError, get_db
from database.models import get_user_by_email


friends_bp = Blueprint("friends", __name__)
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


@friends_bp.before_request
def validate_friends_csrf():
    if request.method in {"POST", "PATCH", "DELETE"}:
        submitted = request.headers.get("X-CSRF-Token", "")
        if not submitted or not hmac.compare_digest(submitted, csrf_token()):
            return jsonify({"error": "Invalid security token."}), 400
    return None


def _current_user_id():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return int(user_id)


def _presence_payload(row):
    last_seen = row["last_seen_at"]
    if hasattr(last_seen, "isoformat"):
        last_seen = last_seen.isoformat()

    visible = bool(row["show_online"])
    return {
        "id": row["friend_id"],
        "full_name": row["full_name"],
        "presence_visible": visible,
        "online": visible and bool(row["online"]),
        "last_seen": last_seen if visible else None,
    }


@friends_bp.route("/api/friends", methods=["GET", "POST"])
def friends():
    user_id = _current_user_id()
    if user_id is None:
        return jsonify({"error": "Sign in with an account to use Friends."}), 403

    db = get_db()
    if request.method == "POST":
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Enter a valid email address."}), 400
        email = payload.get("email", "")
        if not isinstance(email, str):
            return jsonify({"error": "Enter a valid email address."}), 400
        email = email.strip().lower()
        if not EMAIL_PATTERN.match(email):
            return jsonify({"error": "Enter a valid email address."}), 400

        friend = get_user_by_email(email)
        if friend is None:
            return jsonify({"error": "No account was found for that email."}), 404
        friend_id = int(friend["id"])
        if friend_id == user_id:
            return jsonify({"error": "You cannot add yourself as a friend."}), 400

        user_a_id, user_b_id = sorted((user_id, friend_id))
        try:
            db.execute(
                """
                INSERT INTO friends (user_a_id, user_b_id)
                VALUES (?, ?)
                """,
                (user_a_id, user_b_id),
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            return jsonify({"error": "You are already friends."}), 409

        return jsonify(
            {"message": f"{friend['full_name']} added to your friends."}
        ), 201

    if db.is_postgres:
        online_expression = """
            CASE WHEN p.last_seen_at >= CURRENT_TIMESTAMP - INTERVAL '90 seconds'
                 THEN TRUE ELSE FALSE END
        """
        default_visibility = "TRUE"
    else:
        online_expression = """
            CASE WHEN p.last_seen_at >= datetime('now', '-90 seconds')
                 THEN 1 ELSE 0 END
        """
        default_visibility = "1"

    rows = db.execute(
        f"""
        SELECT u.id AS friend_id, u.full_name,
               COALESCE(p.show_online, {default_visibility}) AS show_online,
               p.last_seen_at,
               {online_expression} AS online
        FROM friends f
        JOIN users u
          ON u.id = CASE
                WHEN f.user_a_id = ? THEN f.user_b_id
                ELSE f.user_a_id
             END
        LEFT JOIN user_presence p ON p.user_id = u.id
        WHERE f.user_a_id = ? OR f.user_b_id = ?
        ORDER BY online DESC, LOWER(u.full_name)
        """,
        (user_id, user_id, user_id),
    ).fetchall()
    presence = db.execute(
        "SELECT show_online FROM user_presence WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return jsonify(
        {
            "friends": [_presence_payload(row) for row in rows],
            "show_online": bool(presence["show_online"]) if presence else True,
        }
    )


@friends_bp.route("/api/friends/<int:friend_id>", methods=["DELETE"])
def remove_friend(friend_id):
    user_id = _current_user_id()
    if user_id is None:
        return jsonify({"error": "Sign in with an account to use Friends."}), 403
    if friend_id == user_id:
        return jsonify({"error": "Invalid friend."}), 400

    user_a_id, user_b_id = sorted((user_id, friend_id))
    cursor = get_db().execute(
        "DELETE FROM friends WHERE user_a_id = ? AND user_b_id = ?",
        (user_a_id, user_b_id),
    )
    get_db().commit()
    if cursor.rowcount == 0:
        return jsonify({"error": "Friend not found."}), 404
    return jsonify({"message": "Friend removed."})


@friends_bp.route("/api/friends/presence", methods=["PATCH"])
def update_presence_visibility():
    user_id = _current_user_id()
    if user_id is None:
        return jsonify({"error": "Sign in with an account to use Friends."}), 403

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Choose whether to show your online status."}), 400
    show_online = payload.get("show_online")
    if not isinstance(show_online, bool):
        return jsonify({"error": "Choose whether to show your online status."}), 400

    get_db().execute(
        """
        INSERT INTO user_presence (user_id, last_seen_at, show_online)
        VALUES (?, CURRENT_TIMESTAMP, ?)
        ON CONFLICT (user_id) DO UPDATE SET
            last_seen_at = CURRENT_TIMESTAMP,
            show_online = excluded.show_online
        """,
        (user_id, show_online),
    )
    get_db().commit()
    return jsonify({"show_online": show_online})


@friends_bp.route("/api/friends/presence/heartbeat", methods=["POST"])
def update_presence_heartbeat():
    user_id = _current_user_id()
    if user_id is None:
        return jsonify({"error": "Sign in with an account to use Friends."}), 403

    get_db().execute(
        """
        INSERT INTO user_presence (user_id, last_seen_at)
        VALUES (?, CURRENT_TIMESTAMP)
        ON CONFLICT (user_id) DO UPDATE SET
            last_seen_at = CURRENT_TIMESTAMP
        """,
        (user_id,),
    )
    get_db().commit()
    return jsonify({"status": "ok"})
