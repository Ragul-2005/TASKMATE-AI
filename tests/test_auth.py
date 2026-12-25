import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import create_app
from database.db import get_db
from services.sarvam import generate_task_plan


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


if __name__ == "__main__":
    unittest.main()
