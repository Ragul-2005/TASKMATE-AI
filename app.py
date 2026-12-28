
import os
import secrets

from dotenv import load_dotenv
from flask import Flask, jsonify

from auth import auth_bp
from ai import ai_bp
from database.db import close_db, init_db
from friends import friends_bp
from tasks import tasks_bp


load_dotenv()


def create_app(test_config=None):
    app = Flask(__name__)
    database_path = os.environ.get("DATABASE_PATH", "database/taskmate.db")
    if not os.path.isabs(database_path):
        database_path = os.path.join(app.root_path, database_path)

    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", secrets.token_hex(32)),
        DATABASE_URL=os.environ.get("DATABASE_URL"),
        DATABASE=database_path,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "false").lower()
        == "true",
        SESSION_COOKIE_NAME="taskmate_session",
        PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30,
    )

    if test_config:
        app.config.update(test_config)

    app.register_blueprint(auth_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(friends_bp)
    app.register_blueprint(tasks_bp)
    app.teardown_appcontext(close_db)

    @app.route("/api/health")
    def health():
        return jsonify({"status": "running", "application": "TASKMATE AI"})

    with app.app_context():
        init_db()

    return app


app = create_app()


if __name__ == "__main__":
    print("Starting TASKMATE AI...")
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true",
    )
