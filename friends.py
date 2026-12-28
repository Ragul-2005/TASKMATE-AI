import hmac
import re

from flask import (
    Blueprint,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from auth import csrf_token
from database.db import IntegrityError, get_db
from database.models import get_user_by_email, get_user_by_id


friends_bp = Blueprint("friends", __name__)
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MAX_MESSAGE_LENGTH = 2000
MAX_MESSAGES_PER_FETCH = 100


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


def _are_friends(db, user_id, friend_id):
    user_a_id, user_b_id = sorted((user_id, friend_id))
    return db.execute(
        """
        SELECT 1 FROM friends
        WHERE user_a_id = ? AND user_b_id = ?
        """,
        (user_a_id, user_b_id),
    ).fetchone() is not None


def _message_payload(row, user_id):
    created_at = row["created_at"]
    if hasattr(created_at, "isoformat"):
        created_at = created_at.isoformat()
    return {
        "id": row["id"],
        "sender_id": row["sender_id"],
        "mine": int(row["sender_id"]) == user_id,
        "content": row["content"],
        "created_at": created_at,
    }


@friends_bp.route("/friends")
def friends_page():
    user_id = _current_user_id()
    if user_id is None:
        if session.get("is_guest"):
            return redirect(url_for("auth.dashboard"))
        return redirect(url_for("auth.login"))

    user = get_user_by_id(user_id)
    if user is None:
        session.clear()
        return redirect(url_for("auth.login"))
    return render_template("friends.html", user_name=user["full_name"])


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


@friends_bp.route(
    "/api/friends/<int:friend_id>/messages", methods=["GET", "POST"]
)
def friend_messages(friend_id):
    user_id = _current_user_id()
    if user_id is None:
        return jsonify({"error": "Sign in with an account to chat."}), 403

    db = get_db()
    if friend_id == user_id or not _are_friends(db, user_id, friend_id):
        return jsonify({"error": "You can only chat with a friend."}), 404

    if request.method == "POST":
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Enter a message."}), 400
        content = payload.get("content", "")
        if not isinstance(content, str):
            return jsonify({"error": "Enter a valid message."}), 400
        content = content.strip()
        if not content:
            return jsonify({"error": "Enter a message before sending."}), 400
        if len(content) > MAX_MESSAGE_LENGTH:
            return jsonify(
                {"error": "Messages must be 2000 characters or fewer."}
            ), 400

        cursor = db.execute(
            """
            INSERT INTO direct_messages (sender_id, recipient_id, content)
            VALUES (?, ?, ?)
            RETURNING id, sender_id, recipient_id, content, created_at
            """,
            (user_id, friend_id, content),
        )
        message = cursor.fetchone()
        db.commit()
        return jsonify({"message": _message_payload(message, user_id)}), 201

    try:
        after_id = int(request.args.get("after_id", "0"))
    except ValueError:
        return jsonify({"error": "Invalid message cursor."}), 400
    if after_id < 0:
        return jsonify({"error": "Invalid message cursor."}), 400

    if after_id:
        rows = db.execute(
            """
            SELECT id, sender_id, content, created_at
            FROM direct_messages
            WHERE id > ?
              AND ((sender_id = ? AND recipient_id = ?)
                OR (sender_id = ? AND recipient_id = ?))
            ORDER BY id ASC
            LIMIT ?
            """,
            (
                after_id,
                user_id,
                friend_id,
                friend_id,
                user_id,
                MAX_MESSAGES_PER_FETCH,
            ),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT id, sender_id, content, created_at
            FROM direct_messages
            WHERE (sender_id = ? AND recipient_id = ?)
               OR (sender_id = ? AND recipient_id = ?)
            ORDER BY id DESC
            LIMIT ?
            """,
            (
                user_id,
                friend_id,
                friend_id,
                user_id,
                MAX_MESSAGES_PER_FETCH,
            ),
        ).fetchall()
        rows.reverse()

    return jsonify(
        {"messages": [_message_payload(row, user_id) for row in rows]}
    )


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
