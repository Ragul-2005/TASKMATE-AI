from werkzeug.security import check_password_hash, generate_password_hash

from database.db import IntegrityError, get_db


def create_user(full_name, email, password):
    password_hash = generate_password_hash(password)
    db = get_db()
    try:
        cursor = db.execute(
            """
            INSERT INTO users (full_name, email, password_hash)
            VALUES (?, ?, ?)
            RETURNING id
            """,
            (full_name, email, password_hash),
        )
        user_id = cursor.fetchone()["id"]
        db.commit()
    except IntegrityError:
        db.rollback()
        return None

    return get_user_by_id(user_id)


def get_user_by_email(email):
    return get_db().execute(
        "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
        (email,),
    ).fetchone()


def get_user_by_id(user_id):
    return get_db().execute(
        "SELECT * FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()


def verify_password(user, password):
    return check_password_hash(user["password_hash"], password)


def _task_to_dict(row):
    if row is None:
        return None
    return {
        "id": row["id"],
        "title": row["title"],
        "deadline": row["deadline"],
        "priority": row["priority"],
        "estimated_minutes": row["estimated_minutes"],
        "completed": bool(row["completed"]),
        "completed_at": row["completed_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_tasks_for_user(user_id):
    rows = get_db().execute(
        """
        SELECT id, title, deadline, priority, estimated_minutes,
               completed, completed_at, created_at, updated_at
        FROM tasks
        WHERE user_id = ?
        ORDER BY
            completed ASC,
            CASE priority
                WHEN 'high' THEN 0
                WHEN 'medium' THEN 1
                ELSE 2
            END,
            deadline IS NULL,
            deadline ASC,
            created_at DESC
        """,
        (user_id,),
    ).fetchall()
    return [_task_to_dict(row) for row in rows]


def create_task(user_id, title, deadline, priority, estimated_minutes):
    cursor = get_db().execute(
        """
        INSERT INTO tasks
            (user_id, title, deadline, priority, estimated_minutes)
        VALUES (?, ?, ?, ?, ?)
        RETURNING id
        """,
        (user_id, title, deadline, priority, estimated_minutes),
    )
    task_id = cursor.fetchone()["id"]
    get_db().commit()
    return get_task_by_id(task_id, user_id)


def get_task_by_id(task_id, user_id):
    row = get_db().execute(
        """
        SELECT id, title, deadline, priority, estimated_minutes,
               completed, completed_at, created_at, updated_at
        FROM tasks
        WHERE id = ? AND user_id = ?
        """,
        (task_id, user_id),
    ).fetchone()
    return _task_to_dict(row)


def update_task(task_id, user_id, fields):
    allowed = {
        "title",
        "deadline",
        "priority",
        "estimated_minutes",
        "completed",
    }
    updates = {key: value for key, value in fields.items() if key in allowed}
    if not updates:
        return get_task_by_id(task_id, user_id)

    assignments = [f"{key} = ?" for key in updates]
    values = list(updates.values())
    if "completed" in updates:
        if updates["completed"]:
            assignments.append("completed_at = CURRENT_TIMESTAMP")
        else:
            assignments.append("completed_at = NULL")

    values.extend([task_id, user_id])
    cursor = get_db().execute(
        f"""
        UPDATE tasks
        SET {", ".join(assignments)}, updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND user_id = ?
        """,
        values,
    )
    get_db().commit()
    if cursor.rowcount == 0:
        return None
    return get_task_by_id(task_id, user_id)


def delete_task(task_id, user_id):
    cursor = get_db().execute(
        "DELETE FROM tasks WHERE id = ? AND user_id = ?",
        (task_id, user_id),
    )
    get_db().commit()
    return cursor.rowcount > 0


def get_chat_history(owner_key, conversation_key, limit=20):
    rows = get_db().execute(
        """
        SELECT role, content
        FROM chat_messages
        WHERE owner_key = ? AND conversation_key = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (owner_key, conversation_key, limit),
    ).fetchall()
    return [
        {"role": row["role"], "content": row["content"]}
        for row in reversed(rows)
    ]


def append_chat_message(owner_key, conversation_key, role, content):
    get_db().execute(
        """
        INSERT INTO chat_messages
            (owner_key, conversation_key, role, content)
        VALUES (?, ?, ?, ?)
        """,
        (owner_key, conversation_key, role, content),
    )
    get_db().commit()
