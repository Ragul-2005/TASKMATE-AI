import hmac
import re
import secrets
from functools import wraps

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from database.models import (
    create_user,
    get_user_by_email,
    get_user_by_id,
    verify_password,
)


auth_bp = Blueprint("auth", __name__)
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


@auth_bp.app_context_processor
def inject_csrf_token():
    return {"csrf_token": csrf_token()}


@auth_bp.before_request
def validate_csrf():
    if request.method != "POST":
        return None

    submitted = request.form.get("csrf_token", "") or request.headers.get(
        "X-CSRF-Token", ""
    )
    if not submitted or not hmac.compare_digest(submitted, csrf_token()):
        abort(400)
    return None


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id") and not session.get("is_guest"):
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped_view


def _start_session(user=None, remember=False, guest=False):
    session.clear()
    session.permanent = remember
    session["is_guest"] = guest

    if guest:
        session["full_name"] = "Guest"
    else:
        session["user_id"] = user["id"]
        session["full_name"] = user["full_name"]
        session["email"] = user["email"]


@auth_bp.route("/")
def home():
    if session.get("user_id") or session.get("is_guest"):
        return redirect(url_for("auth.dashboard"))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id") or session.get("is_guest"):
        return redirect(url_for("auth.dashboard"))

    errors = {}
    form_data = {"email": ""}

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"
        form_data["email"] = email

        if not email:
            errors["email"] = "Email address is required."
        elif not EMAIL_PATTERN.match(email):
            errors["email"] = "Enter a valid email address."

        if not password:
            errors["password"] = "Password is required."

        if not errors:
            user = get_user_by_email(email)
            if user is None or not verify_password(user, password):
                errors["credentials"] = "Invalid email or password."

        if not errors:
            _start_session(user=user, remember=remember)
            return redirect(url_for("auth.dashboard"))

    return render_template(
        "login.html",
        errors=errors,
        form_data=form_data,
    )


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id") or session.get("is_guest"):
        return redirect(url_for("auth.dashboard"))

    errors = {}
    form_data = {"full_name": "", "email": ""}

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        terms_accepted = request.form.get("terms") == "on"
        form_data.update({"full_name": full_name, "email": email})

        if not full_name:
            errors["full_name"] = "Full name is required."
        elif len(full_name) < 2:
            errors["full_name"] = "Full name must be at least 2 characters."

        if not email:
            errors["email"] = "Email address is required."
        elif not EMAIL_PATTERN.match(email):
            errors["email"] = "Enter a valid email address."

        if not password:
            errors["password"] = "Password is required."
        elif len(password) < 8:
            errors["password"] = "Password must be at least 8 characters."

        if not confirm_password:
            errors["confirm_password"] = "Please confirm your password."
        elif password != confirm_password:
            errors["confirm_password"] = "Passwords do not match."

        if not terms_accepted:
            errors["terms"] = "Accept the terms to create an account."

        if not errors:
            user = create_user(full_name, email, password)
            if user is None:
                errors["email"] = "An account already exists for this email."
            else:
                _start_session(user=user)
                flash("Your account has been created.", "success")
                return redirect(url_for("auth.dashboard"))

    return render_template(
        "register.html",
        errors=errors,
        form_data=form_data,
    )


@auth_bp.route("/guest", methods=["POST"])
def guest():
    _start_session(guest=True)
    return redirect(url_for("auth.dashboard"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    errors = {}
    success = False
    email = ""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if not email:
            errors["email"] = "Email address is required."
        elif not EMAIL_PATTERN.match(email):
            errors["email"] = "Enter a valid email address."
        else:
            success = True

    return render_template(
        "forgot_password.html",
        errors=errors,
        success=success,
        email=email,
    )


@auth_bp.route("/dashboard")
@login_required
def dashboard():
    user = None
    if session.get("user_id"):
        user = get_user_by_id(session["user_id"])
        if user is None:
            session.clear()
            return redirect(url_for("auth.login"))

    full_name = user["full_name"] if user else session.get("full_name", "Guest")
    email = user["email"] if user else "Demo session"
    member_since = user["created_at"] if user else "Today"
    return render_template(
        "index.html",
        user_name=full_name,
        user_email=email,
        member_since=member_since,
        is_guest=session.get("is_guest", False),
    )


@auth_bp.route("/tasks")
@login_required
def tasks_page():
    return render_template("tasks.html")


@auth_bp.route("/calendar")
@login_required
def calendar_page():
    return render_template("calendar.html")


@auth_bp.route("/translate")
@login_required
def translation_page():
    return render_template("translate.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
