import os
import io
from datetime import date, datetime
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app import create_app
from database.db import get_db
from database.models import get_chat_history
from database.db import normalize_database_url
from services.sarvam import (
    SUPPORTED_LANGUAGES,
    TRANSLATION_LANGUAGES,
    generate_task_chat,
    generate_task_plan,
    recommend_next_task,
    generate_general_chat,
    identify_text_language,
    dictate_audio,
    synthesize_speech,
    transcribe_audio,
    translate_text,
    transliterate_text,
)
from services.rescheduling import build_reschedule_plan
from services.streak import build_streak_summary


class AuthFlowTests(unittest.TestCase):
    def setUp(self):
        database_file = tempfile.NamedTemporaryFile(delete=False)
        database_file.close()
        self.database_path = database_file.name
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "DATABASE": self.database_path,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        os.unlink(self.database_path)

    def _csrf(self):
        with self.client.session_transaction() as session:
            return session["csrf_token"]

    def test_dashboard_requires_authentication(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_postgres_url_normalization(self):
        self.assertEqual(
            normalize_database_url("postgres://host/taskmate"),
            "postgresql://host/taskmate",
        )

    def test_tasks_page_requires_authentication(self):
        response = self.client.get("/tasks")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_registration_login_and_logout(self):
        self.client.get("/register")
        registration = self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Test User",
                "email": "test@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )
        self.assertEqual(registration.status_code, 200)
        self.assertIn(b"Test User", registration.data)
        self.assertIn(b"test@example.com", registration.data)
        self.assertIn(b"Personal details", registration.data)
        self.assertIn(b"Achievements", registration.data)

        self.client.post("/logout", data={"csrf_token": self._csrf()})

        self.client.get("/login")
        login = self.client.post(
            "/login",
            data={
                "csrf_token": self._csrf(),
                "email": "test@example.com",
                "password": "password123",
            },
            follow_redirects=True,
        )
        self.assertEqual(login.status_code, 200)
        self.assertIn(b"Test User", login.data)

    def test_guest_access(self):
        self.client.get("/login")
        response = self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Guest", response.data)

    def test_friends_presence_and_privacy(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "First Friend",
                "email": "first@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        other_client = self.app.test_client()
        other_client.get("/register")
        with other_client.session_transaction() as other_session:
            other_csrf = other_session["csrf_token"]
        other_client.post(
            "/register",
            data={
                "csrf_token": other_csrf,
                "full_name": "Second Friend",
                "email": "second@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )
        with other_client.session_transaction() as other_session:
            other_csrf = other_session["csrf_token"]

        csrf = self._csrf()
        added = self.client.post(
            "/api/friends",
            headers={"X-CSRF-Token": csrf},
            json={"email": " SECOND@example.com "},
        )
        self.assertEqual(added.status_code, 201)
        duplicate = self.client.post(
            "/api/friends",
            headers={"X-CSRF-Token": csrf},
            json={"email": "second@example.com"},
        )
        self.assertEqual(duplicate.status_code, 409)
        self_add = self.client.post(
            "/api/friends",
            headers={"X-CSRF-Token": csrf},
            json={"email": "first@example.com"},
        )
        self.assertEqual(self_add.status_code, 400)

        dashboard = self.client.get("/dashboard")
        self.assertNotIn(b'id="friendsPanel"', dashboard.data)
        friends_page = self.client.get("/friends")
        self.assertEqual(friends_page.status_code, 200)
        self.assertIn(b'id="friendsPanel"', friends_page.data)
        self.assertIn(b'id="friendChatDialog"', friends_page.data)
        self.assertIn(b'id="friendChatForm"', friends_page.data)

        friend_id = self.client.get("/api/friends").get_json()["friends"][0]["id"]
        blank_message = self.client.post(
            f"/api/friends/{friend_id}/messages",
            headers={"X-CSRF-Token": csrf},
            json={"content": "   "},
        )
        self.assertEqual(blank_message.status_code, 400)
        long_message = self.client.post(
            f"/api/friends/{friend_id}/messages",
            headers={"X-CSRF-Token": csrf},
            json={"content": "a" * 2001},
        )
        self.assertEqual(long_message.status_code, 400)

        sent = self.client.post(
            f"/api/friends/{friend_id}/messages",
            headers={"X-CSRF-Token": csrf},
            json={"content": "Want to study this topic together?"},
        )
        self.assertEqual(sent.status_code, 201)
        first_message = sent.get_json()["message"]
        received = other_client.get(
            f"/api/friends/{first_message['sender_id']}/messages"
        )
        self.assertEqual(
            received.get_json()["messages"][0]["content"],
            "Want to study this topic together?",
        )
        self.assertFalse(received.get_json()["messages"][0]["mine"])

        reply = other_client.post(
            f"/api/friends/{first_message['sender_id']}/messages",
            headers={"X-CSRF-Token": other_csrf},
            json={"content": "Sure, let's do it!"},
        )
        self.assertEqual(reply.status_code, 201)
        new_messages = self.client.get(
            f"/api/friends/{friend_id}/messages"
            f"?after_id={first_message['id']}"
        ).get_json()["messages"]
        self.assertEqual(len(new_messages), 1)
        self.assertFalse(new_messages[0]["mine"])

        other_client.post(
            "/api/friends/presence/heartbeat",
            headers={"X-CSRF-Token": other_csrf},
        )
        friends = self.client.get("/api/friends").get_json()["friends"]
        self.assertEqual(len(friends), 1)
        self.assertTrue(friends[0]["online"])
        self.assertTrue(friends[0]["presence_visible"])

        hidden = other_client.patch(
            "/api/friends/presence",
            headers={"X-CSRF-Token": other_csrf},
            json={"show_online": False},
        )
        self.assertEqual(hidden.status_code, 200)
        friend = self.client.get("/api/friends").get_json()["friends"][0]
        self.assertFalse(friend["presence_visible"])
        self.assertFalse(friend["online"])
        self.assertIsNone(friend["last_seen"])

        removed = self.client.delete(
            f"/api/friends/{friend['id']}",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(self.client.get("/api/friends").get_json()["friends"], [])
        self.assertEqual(
            self.client.get(f"/api/friends/{friend_id}/messages").status_code,
            404,
        )

    def test_friends_api_rejects_guests_and_invalid_csrf(self):
        self.client.get("/login")
        self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
        )
        self.client.get("/dashboard")
        csrf = self._csrf()
        rejected = self.client.get("/api/friends")
        self.assertEqual(rejected.status_code, 403)

        invalid_csrf = self.client.post(
            "/api/friends/presence/heartbeat",
            headers={"X-CSRF-Token": "invalid"},
        )
        self.assertEqual(invalid_csrf.status_code, 400)

    def test_friends_page_requires_a_registered_account(self):
        response = self.client.get("/friends")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_duplicate_email_is_rejected_and_password_is_hashed(self):
        self.client.get("/register")
        data = {
            "csrf_token": self._csrf(),
            "full_name": "First User",
            "email": "duplicate@example.com",
            "password": "password123",
            "confirm_password": "password123",
            "terms": "on",
        }
        self.client.post("/register", data=data)
        self.client.get("/dashboard")

        with self.app.app_context():
            row = get_db().execute(
                "SELECT password_hash FROM users WHERE email = ?",
                ("duplicate@example.com",),
            ).fetchone()
        self.assertNotEqual(row["password_hash"], "password123")
        self.assertTrue(row["password_hash"].startswith("scrypt:"))

        self.client.post("/logout", data={"csrf_token": self._csrf()})
        self.client.get("/register")
        data["full_name"] = "Second User"
        data["csrf_token"] = self._csrf()
        response = self.client.post("/register", data=data)
        self.assertIn(b"An account already exists", response.data)

    def test_authenticated_task_crud(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Task User",
                "email": "tasks@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        csrf = self._csrf()
        create_response = self.client.post(
            "/api/tasks",
            headers={"X-CSRF-Token": csrf},
            json={
                "title": "Prepare demo",
                "deadline": "2026-12-31",
                "priority": "high",
                "estimated_minutes": 45,
            },
        )
        self.assertEqual(create_response.status_code, 201)
        task = create_response.get_json()
        self.assertEqual(task["title"], "Prepare demo")
        self.assertFalse(task["completed"])

        list_response = self.client.get("/api/tasks")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.get_json()), 1)

        update_response = self.client.patch(
            f"/api/tasks/{task['id']}",
            headers={"X-CSRF-Token": csrf},
            json={"completed": True, "priority": "low"},
        )
        self.assertEqual(update_response.status_code, 200)
        updated = update_response.get_json()
        self.assertTrue(updated["completed"])
        self.assertEqual(updated["priority"], "low")

        delete_response = self.client.delete(
            f"/api/tasks/{task['id']}",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(self.client.get("/api/tasks").get_json(), [])

    def test_task_api_orders_priorities_high_to_low(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Priority User",
                "email": "priority@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        csrf = self._csrf()
        for title, priority in [
            ("Low task", "low"),
            ("Medium task", "medium"),
            ("High task", "high"),
        ]:
            response = self.client.post(
                "/api/tasks",
                headers={"X-CSRF-Token": csrf},
                json={
                    "title": title,
                    "priority": priority,
                    "estimated_minutes": 30,
                },
            )
            self.assertEqual(response.status_code, 201)

        priorities = [
            task["priority"]
            for task in self.client.get("/api/tasks").get_json()
        ]
        self.assertEqual(priorities, ["high", "medium", "low"])

    def test_reschedule_plan_prioritizes_and_uses_daily_capacity(self):
        plan = build_reschedule_plan(
            [
                {
                    "id": 1,
                    "title": "Medium task",
                    "deadline": "2000-01-01",
                    "priority": "medium",
                    "estimated_minutes": 45,
                    "completed": False,
                },
                {
                    "id": 2,
                    "title": "High task",
                    "deadline": "2000-01-02",
                    "priority": "high",
                    "estimated_minutes": 30,
                    "completed": False,
                },
            ],
            available_minutes_per_day=60,
            horizon_days=2,
            today=date(2026, 12, 26),
        )

        self.assertEqual(
            [proposal["title"] for proposal in plan["proposals"]],
            ["High task", "Medium task"],
        )
        self.assertEqual(
            plan["proposals"][1]["suggested_deadline"],
            "2026-12-27",
        )

    def test_reschedule_plan_does_not_consume_capacity_when_unscheduled(self):
        plan = build_reschedule_plan(
            [
                {
                    "id": 1,
                    "title": "Too large",
                    "deadline": "2000-01-01",
                    "priority": "high",
                    "estimated_minutes": 300,
                    "completed": False,
                },
                {
                    "id": 2,
                    "title": "Fits",
                    "deadline": "2000-01-02",
                    "priority": "medium",
                    "estimated_minutes": 30,
                    "completed": False,
                },
            ],
            available_minutes_per_day=60,
            horizon_days=2,
            today=date(2026, 12, 26),
        )

        self.assertEqual(
            [proposal["title"] for proposal in plan["proposals"]],
            ["Fits"],
        )
        self.assertEqual(plan["unscheduled"][0]["title"], "Too large")

    def test_streak_summary_current_and_longest(self):
        summary = build_streak_summary(
            [
                {"completed_at": "2026-12-24"},
                {"completed_at": "2026-12-25"},
                {"completed_at": "2026-12-26"},
                {"completed_at": "2026-12-20"},
                {"completed_at": "2026-12-21"},
            ],
            today=date(2026, 12, 26),
        )
        self.assertEqual(summary["current_streak"], 3)
        self.assertEqual(summary["longest_streak"], 3)

    def test_streak_endpoint(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Streak User",
                "email": "streak@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        response = self.client.get("/api/tasks/streak")
        self.assertEqual(response.status_code, 200)
        self.assertIn("current_streak", response.get_json())
        self.assertIn("longest_streak", response.get_json())

    def test_reschedule_proposal_and_apply(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Reschedule User",
                "email": "reschedule@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )
        task = self.client.post(
            "/api/tasks",
            headers={"X-CSRF-Token": self._csrf()},
            json={
                "title": "Overdue task",
                "deadline": "2000-01-01",
                "priority": "high",
                "estimated_minutes": 30,
            },
        ).get_json()

        proposal = self.client.post(
            "/api/tasks/reschedule/proposal",
            headers={"X-CSRF-Token": self._csrf()},
            json={
                "available_minutes_per_day": 60,
                "horizon_days": 7,
            },
        )
        self.assertEqual(proposal.status_code, 200)
        self.assertEqual(len(proposal.get_json()["proposals"]), 1)

        applied = self.client.post(
            "/api/tasks/reschedule/apply",
            headers={"X-CSRF-Token": self._csrf()},
            json={
                "available_minutes_per_day": 60,
                "horizon_days": 7,
            },
        )
        self.assertEqual(applied.status_code, 200)
        self.assertEqual(applied.get_json()["updated"], 1)

        updated_task = next(
            item
            for item in self.client.get("/api/tasks").get_json()
            if item["id"] == task["id"]
        )
        self.assertNotEqual(updated_task["deadline"], "2000-01-01")

    def test_calendar_api_and_completion_date(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Calendar User",
                "email": "calendar@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        today = date.today().isoformat()
        task = self.client.post(
            "/api/tasks",
            headers={"X-CSRF-Token": self._csrf()},
            json={
                "title": "Calendar task",
                "deadline": today,
                "priority": "high",
                "estimated_minutes": 30,
            },
        ).get_json()

        completed = self.client.patch(
            f"/api/tasks/{task['id']}",
            headers={"X-CSRF-Token": self._csrf()},
            json={"completed": True},
        )
        self.assertEqual(completed.status_code, 200)
        self.assertIsNotNone(completed.get_json()["completed_at"])

        response = self.client.get(
            f"/api/tasks/calendar?month={today[:7]}"
        )
        self.assertEqual(response.status_code, 200)
        calendar_tasks = response.get_json()["tasks"]
        self.assertEqual(len(calendar_tasks), 1)
        self.assertEqual(calendar_tasks[0]["title"], "Calendar task")

        page = self.client.get("/calendar")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"calendarGrid", page.data)

    def test_completed_at_migration_backfills_existing_task(self):
        database_file = tempfile.NamedTemporaryFile(delete=False)
        database_file.close()
        migration_path = database_file.name

        connection = __import__("sqlite3").connect(migration_path)
        connection.executescript(
            """
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                deadline TEXT,
                priority TEXT NOT NULL DEFAULT 'medium',
                estimated_minutes INTEGER NOT NULL DEFAULT 30,
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO tasks (
                user_id, title, completed, updated_at
            ) VALUES (1, 'Existing completed task', 1, '2026-12-25');
            """
        )
        connection.commit()
        connection.close()

        migration_app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "migration-test",
                "DATABASE": migration_path,
            }
        )
        with migration_app.app_context():
            row = get_db().execute(
                "SELECT completed_at FROM tasks WHERE id = 1"
            ).fetchone()
        self.assertEqual(row["completed_at"], "2026-12-25")
        os.unlink(migration_path)

    def test_guest_task_crud(self):
        self.client.get("/login")
        self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
            follow_redirects=True,
        )
        csrf = self._csrf()
        response = self.client.post(
            "/api/tasks",
            headers={"X-CSRF-Token": csrf},
            json={"title": "Guest task"},
        )
        self.assertEqual(response.status_code, 201)
        task = response.get_json()
        self.assertTrue(task["id"].startswith("guest-"))

        response = self.client.patch(
            f"/api/tasks/{task['id']}",
            headers={"X-CSRF-Token": csrf},
            json={"completed": True},
        )
        self.assertTrue(response.get_json()["completed"])

    def test_ai_plan_endpoint(self):
        self.client.get("/login")
        self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
            follow_redirects=True,
        )
        plan = {
            "summary": "Prepare a clear presentation.",
            "tasks": [
                {
                    "title": "Outline presentation",
                    "priority": "high",
                    "estimated_minutes": 30,
                    "deadline": None,
                }
            ],
        }

        with patch("ai.generate_task_plan", return_value=plan):
            response = self.client.post(
                "/api/ai/plan",
                headers={"X-CSRF-Token": self._csrf()},
                json={"goal": "Prepare my presentation"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), plan)

    def test_guest_next_task_endpoint_uses_only_pending_tasks(self):
        self.client.get("/login")
        self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
            follow_redirects=True,
        )
        csrf = self._csrf()
        pending = self.client.post(
            "/api/tasks",
            headers={"X-CSRF-Token": csrf},
            json={
                "title": "Prepare slides",
                "priority": "high",
                "estimated_minutes": 30,
            },
        ).get_json()
        completed = self.client.post(
            "/api/tasks",
            headers={"X-CSRF-Token": csrf},
            json={"title": "Old task"},
        ).get_json()
        self.client.patch(
            f"/api/tasks/{completed['id']}",
            headers={"X-CSRF-Token": csrf},
            json={"completed": True},
        )
        decision = {
            "recommended_task": pending,
            "recommendation_probability": 0.8,
            "options": [],
            "explanation": "Start with the task that fits this focus block.",
        }

        with patch("ai.recommend_next_task", return_value=decision) as recommend:
            response = self.client.post(
                "/api/ai/decide-next-task",
                headers={"X-CSRF-Token": csrf},
                json={"available_minutes": 45},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), decision)
        recommend.assert_called_once_with(
            [pending],
            45,
        )

        invalid_time = self.client.post(
            "/api/ai/decide-next-task",
            headers={"X-CSRF-Token": csrf},
            json={"available_minutes": True},
        )
        self.assertEqual(invalid_time.status_code, 400)
        self.assertEqual(recommend.call_count, 1)

    def test_next_task_endpoint_rejects_empty_pending_list(self):
        self.client.get("/login")
        self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
            follow_redirects=True,
        )

        with patch("ai.recommend_next_task") as recommend:
            response = self.client.post(
                "/api/ai/decide-next-task",
                headers={"X-CSRF-Token": self._csrf()},
                json={"available_minutes": 30},
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("pending task", response.get_json()["error"])
        recommend.assert_not_called()

    def test_sarvam_service_parses_json_response(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=(
                            '{"summary":"Test plan","tasks":[{"title":"Write outline",'
                            '"priority":"high","estimated_minutes":30,"deadline":null}]}'
                        )
                    )
                )
            ]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=lambda **_kwargs: response)
        )

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            plan = generate_task_plan("Plan my presentation", client=client)

        self.assertEqual(plan["summary"], "Test plan")
        self.assertEqual(plan["tasks"][0]["title"], "Write outline")

    def test_sarvam_prism_recommends_task_and_explains_probability(self):
        prism_response = SimpleNamespace(
            answers={
                "next_task": SimpleNamespace(
                    type="choice",
                    choice="task-1",
                    confidence=0.82,
                    probabilities={
                        "task-1": 0.68,
                        "task-2": 0.22,
                        "defer": 0.10,
                    },
                )
            }
        )
        explanation_response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Start with the urgent task; it fits your time."
                    )
                )
            ]
        )
        decisions_create = Mock(return_value=prism_response)
        client = SimpleNamespace(
            decisions=SimpleNamespace(create=decisions_create),
            chat=SimpleNamespace(
                completions=Mock(return_value=explanation_response)
            ),
        )
        task = {
            "id": "task-1",
            "title": "Prepare slides",
            "priority": "high",
            "estimated_minutes": 30,
            "deadline": date(2026, 12, 31),
            "completed": False,
        }
        second_task = {
            "id": "task-2",
            "title": "Review notes",
            "priority": "medium",
            "estimated_minutes": 45,
            "deadline": None,
        }

        decision = recommend_next_task(
            [task, second_task],
            60,
            client=client,
        )

        self.assertEqual(decisions_create.call_args.kwargs["model"], "sarvam-prism")
        self.assertEqual(
            decisions_create.call_args.kwargs["questions"]["next_task"]["criteria"][
                "defer"
            ],
            "None of the listed tasks is a suitable choice for this focus block.",
        )
        self.assertEqual(decision["recommended_task"]["id"], "task-1")
        self.assertEqual(decision["recommendation_probability"], 0.68)
        self.assertEqual(
            decision["explanation"],
            "Start with the urgent task; it fits your time.",
        )
        self.assertEqual(
            [option["probability"] for option in decision["options"]],
            [0.68, 0.22, 0.10],
        )
        self.assertEqual(
            decisions_create.call_args.kwargs["state"]["pending_tasks"][0][
                "deadline"
            ],
            "2026-12-31",
        )

    def test_sarvam_prism_can_recommend_defer(self):
        client = SimpleNamespace(
            decisions=SimpleNamespace(
                create=Mock(
                    return_value=SimpleNamespace(
                        answers={
                            "next_task": SimpleNamespace(
                                type="choice",
                                choice="defer",
                                confidence=0.75,
                                probabilities={"task-1": 0.25, "defer": 0.75},
                            )
                        }
                    )
                )
            ),
            chat=SimpleNamespace(
                completions=Mock(
                    return_value=SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(
                                    content="Choose a longer focus block first."
                                )
                            )
                        ]
                    )
                )
            ),
        )

        decision = recommend_next_task(
            [
                {
                    "id": "task-1",
                    "title": "Write report",
                    "priority": "medium",
                    "estimated_minutes": 120,
                    "deadline": None,
                }
            ],
            30,
            client=client,
        )

        self.assertIsNone(decision["recommended_task"])
        self.assertEqual(decision["selected_option"], "defer")
        self.assertEqual(decision["recommendation_probability"], 0.75)

    def test_sarvam_service_chat_response(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Break the task into three smaller steps."
                    )
                )
            ]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=lambda **_kwargs: response)
        )

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            answer = generate_task_chat(
                {"title": "Prepare presentation"},
                "How should I start?",
                client=client,
            )

        self.assertEqual(answer, "Break the task into three smaller steps.")

    def test_sarvam_general_chat_response(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="A normal answer.")
                )
            ]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=lambda **_kwargs: response)
        )

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            answer = generate_general_chat(
                "Explain photosynthesis.",
                client=client,
            )

        self.assertEqual(answer, "A normal answer.")

    def test_supported_mother_tongue_languages(self):
        self.assertEqual(
            set(SUPPORTED_LANGUAGES),
            {"en-IN", "ta-IN", "hi-IN", "ml-IN", "kn-IN", "te-IN"},
        )

    def test_full_translation_language_list(self):
        self.assertEqual(
            set(TRANSLATION_LANGUAGES),
            {
                "en-IN", "bn-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN",
                "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN", "as-IN",
                "brx-IN", "doi-IN", "kok-IN", "ks-IN", "mai-IN",
                "mni-IN", "ne-IN", "sa-IN", "sat-IN", "sd-IN", "ur-IN",
            },
        )

    def test_sarvam_chat_serializes_postgres_datetime(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Start with an outline.")
                )
            ]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=lambda **_kwargs: response)
        )

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            answer = generate_task_chat(
                {
                    "title": "Prepare presentation",
                    "created_at": datetime(2026, 12, 26, 5, 41, 15),
                },
                "How should I start?",
                client=client,
            )

        self.assertEqual(answer, "Start with an outline.")

    def test_sarvam_service_transcribes_audio(self):
        response = SimpleNamespace(
            transcript="இன்று ஒரு வேலை செய்ய வேண்டும்",
            language_code="ta-IN",
        )
        client = SimpleNamespace(
            speech_to_text=SimpleNamespace(
                transcribe=lambda **_kwargs: response
            )
        )

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            result = transcribe_audio(b"audio", "ta-IN", client=client)

        self.assertEqual(result["transcript"], "இன்று ஒரு வேலை செய்ய வேண்டும்")
        self.assertEqual(result["language_code"], "ta-IN")

    def test_sarvam_service_dictates_audio(self):
        response = SimpleNamespace(
            text="Prepare the presentation clearly.",
            transcript="prepare presentation",
            language_code="en-IN",
        )
        client = SimpleNamespace(
            dictate=SimpleNamespace(
                transcribe=lambda **_kwargs: response
            )
        )

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            result = dictate_audio(b"audio", "en-IN", client=client)

        self.assertEqual(result["transcript"], "Prepare the presentation clearly.")
        self.assertEqual(result["engine"], "dictate")

    def test_sarvam_service_synthesizes_speech(self):
        response = SimpleNamespace(
            audios=["UklGRiQAAA..."]
        )
        client = SimpleNamespace(
            text_to_speech=SimpleNamespace(
                convert=lambda **_kwargs: response
            )
        )

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            with patch(
                "services.sarvam.base64.b64decode",
                return_value=b"RIFFaudio",
            ):
                audio = synthesize_speech(
                    "Start with an outline.",
                    "en-IN",
                    client=client,
                )

        self.assertEqual(audio, b"RIFFaudio")

    def test_sarvam_translation_services(self):
        response = SimpleNamespace(
            translated_text="Hello",
            source_language_code="ta-IN",
        )
        transliteration = SimpleNamespace(
            transliterated_text="vanakkam",
            source_language_code="ta-IN",
        )
        identification = SimpleNamespace(
            language_code="ta-IN",
            script_code="Taml",
        )
        client = SimpleNamespace(
            text=SimpleNamespace(
                translate=lambda **_kwargs: response,
                transliterate=lambda **_kwargs: transliteration,
                identify_language=lambda **_kwargs: identification,
            )
        )

        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-key"}):
            translation = translate_text(
                "வணக்கம்",
                "ta-IN",
                "en-IN",
                client=client,
            )
            transliteration_result = transliterate_text(
                "வணக்கம்",
                "ta-IN",
                "en-IN",
                client=client,
            )
            detected = identify_text_language(
                "வணக்கம்",
                client=client,
            )

        self.assertEqual(translation["translated_text"], "Hello")
        self.assertEqual(
            transliteration_result["transliterated_text"],
            "vanakkam",
        )
        self.assertEqual(detected["language_code"], "ta-IN")

    def test_contextual_task_chat(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Chat User",
                "email": "chat@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )
        task = self.client.post(
            "/api/tasks",
            headers={"X-CSRF-Token": self._csrf()},
            json={"title": "Prepare presentation"},
        ).get_json()

        page = self.client.get(f"/tasks/{task['id']}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Prepare presentation", page.data)
        self.assertIn(b"Ask about this task", page.data)

        with patch(
            "ai.generate_task_chat",
            return_value="Start with a clear outline.",
        ) as mocked_chat:
            response = self.client.post(
                "/api/ai/chat",
                headers={"X-CSRF-Token": self._csrf()},
                json={
                    "task_id": task["id"],
                    "message": "How should I start?",
                    "language_code": "ml-IN",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["answer"],
            "Start with a clear outline.",
        )
        self.assertEqual(
            mocked_chat.call_args.kwargs["response_language"],
            "ml-IN",
        )

    def test_general_ai_chat_page_and_endpoint(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "General AI User",
                "email": "generalai@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        page = self.client.get("/ai")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"GENERAL AI ASSISTANT", page.data)
        self.assertNotIn(b"generalResponseLanguage", page.data)

        with self.client.session_transaction() as session:
            session["general_chat_history"] = [
                {
                    "role": "assistant",
                    "content": "x" * 300,
                }
            ] * 20

        with patch(
            "ai.generate_general_chat",
            return_value="Here is a normal answer.",
        ) as mocked_chat:
            response = self.client.post(
                "/api/ai/general",
                headers={"X-CSRF-Token": self._csrf()},
                json={
                    "message": "Explain gravity.",
                    "language_code": "hi-IN",
                },
            )

        self.assertEqual(response.status_code, 200)
        set_cookie = response.headers.get("Set-Cookie", "")
        self.assertLess(len(set_cookie), 4093)
        self.assertEqual(
            response.get_json()["answer"],
            "Here is a normal answer.",
        )
        self.assertEqual(
            mocked_chat.call_args.kwargs["response_language"],
            "hi-IN",
        )

        with self.client.session_transaction() as session:
            user_id = session["user_id"]
            self.assertNotIn("general_chat_history", session)
            self.assertNotIn("ai_chat_histories", session)

        with self.app.app_context():
            history = get_chat_history(
                f"user:{user_id}",
                "general",
                limit=20,
            )
        self.assertEqual(
            [message["role"] for message in history],
            ["user", "assistant"],
        )

    def test_task_chat_template_has_voice_input(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Voice Chat User",
                "email": "voicechat@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )
        task = self.client.post(
            "/api/tasks",
            headers={"X-CSRF-Token": self._csrf()},
            json={"title": "Voice task"},
        ).get_json()

        response = self.client.get(f"/tasks/{task['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"chatVoiceButton", response.data)
        self.assertIn(b"chatVoiceLanguage", response.data)
        self.assertNotIn(b"chatSpeechLanguage", response.data)
        self.assertNotIn(b"Speak latest answer", response.data)

    def test_transcribe_endpoint(self):
        self.client.get("/login")
        self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
            follow_redirects=True,
        )

        with patch(
            "ai.transcribe_audio",
            return_value={
                "transcript": "Prepare presentation",
                "language_code": "en-IN",
            },
        ):
            response = self.client.post(
                "/api/ai/transcribe",
                headers={"X-CSRF-Token": self._csrf()},
                data={
                    "language_code": "en-IN",
                    "audio": (io.BytesIO(b"audio"), "recording.webm"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["transcript"],
            "Prepare presentation",
        )

    def test_dictate_endpoint(self):
        self.client.get("/login")
        self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
            follow_redirects=True,
        )

        with patch(
            "ai.dictate_audio",
            return_value={
                "transcript": "Prepare presentation",
                "raw_transcript": "prepare presentation",
                "language_code": "en-IN",
                "engine": "dictate",
            },
        ):
            response = self.client.post(
                "/api/ai/dictate",
                headers={"X-CSRF-Token": self._csrf()},
                data={
                    "language_code": "en-IN",
                    "audio": (io.BytesIO(b"audio"), "recording.webm"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["engine"], "dictate")

    def test_speak_endpoint(self):
        self.client.get("/login")
        self.client.post(
            "/guest",
            data={"csrf_token": self._csrf()},
            follow_redirects=True,
        )

        with patch(
            "ai.synthesize_speech",
            return_value=b"RIFFaudio",
        ):
            response = self.client.post(
                "/api/ai/speak",
                headers={"X-CSRF-Token": self._csrf()},
                json={
                    "text": "Start with an outline.",
                    "language_code": "en-IN",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "audio/wav")
        self.assertEqual(response.data, b"RIFFaudio")

    def test_translation_endpoint_and_page(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Translation User",
                "email": "translation@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        page = self.client.get("/translate")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Translation", page.data)

        with patch(
            "ai.translate_text",
            return_value={
                "translated_text": "Hello",
                "source_language_code": "ta-IN",
                "target_language_code": "en-IN",
            },
        ):
            response = self.client.post(
                "/api/ai/translate",
                headers={"X-CSRF-Token": self._csrf()},
                json={
                    "text": "வணக்கம்",
                    "source_language_code": "ta-IN",
                    "target_language_code": "en-IN",
                    "action": "translate",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["translated_text"], "Hello")

    def test_tasks_page_shows_pending_and_completed_sections(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Tasks Page User",
                "email": "taskspage@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        response = self.client.get("/tasks")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"To complete", response.data)
        self.assertIn(b"Completed", response.data)
        self.assertIn(b"pendingCount", response.data)
        self.assertIn(b"Back to dashboard", response.data)
        self.assertIn(b"rescheduleButton", response.data)

    def test_dashboard_template_has_high_priority_preview_and_see_more(self):
        self.client.get("/register")
        self.client.post(
            "/register",
            data={
                "csrf_token": self._csrf(),
                "full_name": "Dashboard User",
                "email": "dashboard@example.com",
                "password": "password123",
                "confirm_password": "password123",
                "terms": "on",
            },
            follow_redirects=True,
        )

        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Tasks to focus on", response.data)
        self.assertIn(b"See more tasks", response.data)


if __name__ == "__main__":
    unittest.main()
