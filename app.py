# ===== SmartAttend - Main Flask file =====
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps
from urllib.parse import urlparse

from flask import (Flask, render_template, request, jsonify,
                   session, redirect, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import config                      # also loads the .env file
from database import get_db, init_db
from face_routes import face_bp
from services import notification_service
from services import report_service
from services import security_service
BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def load_secret_key():
    """Use SECRET_KEY from .env, or create a random one once and keep it private."""
    key = os.environ.get("SECRET_KEY", "").strip()
    if len(key) >= 32:
        return key
    path = os.path.join(BASE_DIR, "instance", "secret.key")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            saved = f.read().strip()
        if len(saved) >= 32:
            return saved
    key = secrets.token_hex(32)
    with open(path, "w", encoding="utf-8") as f:
        f.write(key)
    return key


app = Flask(__name__)
app.secret_key = load_secret_key()
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024     # reject uploads bigger than 8 MB
# Hosting: on the server (PRODUCTION=1) the site sits behind the Caddy web server with HTTPS
if os.environ.get("PRODUCTION") == "1":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.config["SESSION_COOKIE_SECURE"] = True
# Create the database, then the Phase 12 additions
init_db()
security_service.ensure_schema()
app.register_blueprint(face_bp)

# ---------- Rules ----------
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")
BRANCHES = [
    "BCA", "BBA", "B.Com", "B.Sc (Physics)", "B.Sc (Chemistry)",
    "B.Sc (Mathematics)", "B.A (English)", "B.A (Economics)",
    "B.Tech CSE", "B.Tech ECE", "B.Tech Mechanical", "B.Tech Civil",
    "MCA", "MBA", "M.Com", "M.Sc",
]
SEMESTERS = ["1", "2", "3", "4", "5", "6", "7", "8"]
LOW_ATTENDANCE = 75
HOME_FOR_ROLE = {"admin": "/admin/dashboard", "teacher": "/teacher/dashboard",
                 "student": "/student/dashboard"}


# ---------- Helpers ----------
def login_required(*roles):
    """For pages: only the listed roles may open the page."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if session.get("role") not in roles:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapper
    return decorator


def api_roles(*roles):
    """For APIs: return a JSON error if the role is not allowed."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if session.get("role") not in roles:
                return jsonify(success=False, message="Please log in again."), 401
            return view(*args, **kwargs)
        return wrapper
    return decorator


admin_api = api_roles("admin")


def make_temp_password(length=8):
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def nice_date(iso):
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d %b %Y, %A")


def nice_time(value):
    return datetime.strptime(value, "%H:%M:%S").strftime("%I:%M %p")


def dashboard_numbers():
    today = date.today().isoformat()
    db = get_db()
    total_students = db.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    total_teachers = db.execute("SELECT COUNT(*) FROM teachers").fetchone()[0]
    present_today = db.execute(
        "SELECT COUNT(*) FROM attendance WHERE date = ? AND status = 'Present'",
        (today,)).fetchone()[0]
    recent = db.execute(
        """SELECT s.name, s.roll_number, s.branch, a.date, a.time
           FROM attendance a JOIN students s ON s.student_id = a.student_id
           WHERE a.status = 'Present'
           ORDER BY a.date DESC, a.time DESC LIMIT 5""").fetchall()
    db.close()
    return dict(
        total_students=total_students, total_teachers=total_teachers,
        present_today=present_today, absent_today=total_students - present_today,
        percent=round(present_today / total_students * 100) if total_students else 0,
        recent=recent,
    )


# ---------- Security checks that run before every request ----------
@app.before_request
def security_checks():
    # 1. Reject changes that were sent from another website
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("Origin")
        if origin and urlparse(origin).netloc != request.host:
            return jsonify(success=False, message="Blocked: the request came from another site."), 403

    if request.endpoint == "static":
        return None

    role = session.get("role")
    if not role:
        return None

    # 2. The account must still exist (deleted teachers and students lose access at once)
    db = get_db()
    row = db.execute("SELECT user_id FROM users WHERE user_id = ? AND role = ?",
                     (session.get("user_id"), role)).fetchone()
    db.close()
    if row is None:
        session.clear()
        if request.endpoint in ("home", "login", "logout"):
            return None
        if request.path.startswith("/api/"):
            return jsonify(success=False, message="Please log in again."), 401
        return redirect(url_for("login"))

    # 3. Temporary or default passwords must be changed first
    if session.get("must_change") and request.endpoint not in (
            "account_page", "api_change_password", "logout"):
        if request.path.startswith("/api/"):
            return jsonify(success=False, message="Change your password first."), 403
        return redirect(url_for("account_page"))
    return None


@app.after_request
def secure_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=()"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


# ---------- Public pages ----------
@app.route("/")
def home():
    return render_template("index.html")


@app.route("/login")
def login():
    role = session.get("role")
    if role in HOME_FOR_ROLE:
        return redirect("/account" if session.get("must_change") else HOME_FOR_ROLE[role])
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- Account page (every role) ----------
@app.route("/account")
@login_required("admin", "teacher", "student")
def account_page():
    role = session["role"]
    student = None
    if role == "student":
        db = get_db()
        student = db.execute(
            """SELECT student_id, name, roll_number, consent_status, consent_date,
                      (face_encoding IS NOT NULL) AS has_face
               FROM students WHERE student_id = ?""",
            (session.get("student_id"),)).fetchone()
        db.close()
    return render_template("account.html", role=role, username=session.get("username"),
                           home_url=HOME_FOR_ROLE[role], student=student,
                           must_change=bool(session.get("must_change")))


# ---------- Admin pages ----------
@app.route("/admin/dashboard")
@login_required("admin")
def admin_dashboard():
    return render_template("admin_dashboard.html", **dashboard_numbers())


@app.route("/admin/register-student")
@login_required("admin")
def register_student_page():
    return render_template("register_student.html", active_page="register",
                           branches=BRANCHES, semesters=SEMESTERS)


@app.route("/admin/students")
@login_required("admin")
def students_page():
    db = get_db()
    students = db.execute("""
        SELECT student_id, name, roll_number, branch, semester, email, parent_phone,
               consent_status, (face_encoding IS NOT NULL) AS has_face
        FROM students ORDER BY student_id DESC
    """).fetchall()
    db.close()
    return render_template("students.html", active_page="students", students=students)


@app.route("/admin/privacy")
@login_required("admin")
def privacy_page():
    db = get_db()
    students = db.execute("""
        SELECT student_id, name, roll_number, branch, consent_status, consent_date,
               (face_encoding IS NOT NULL) AS has_face
        FROM students ORDER BY roll_number
    """).fetchall()
    db.close()
    return render_template("privacy.html", active_page="privacy", students=students,
                           audit=security_service.recent_audit(30))


@app.route("/admin/teachers")
@login_required("admin")
def teachers_page():
    db = get_db()
    teachers = db.execute(
        "SELECT teacher_id, name, email, date(created_at, 'localtime') AS joined "
        "FROM teachers ORDER BY teacher_id DESC").fetchall()
    db.close()
    return render_template("teachers.html", active_page="teachers", teachers=teachers)


# ---------- Pages for admin AND teacher (view only) ----------
@app.route("/teacher/dashboard")
@login_required("teacher")
def teacher_dashboard():
    return render_template("teacher_dashboard.html", active_page="dashboard",
                           **dashboard_numbers())


@app.route("/admin/attendance")
@login_required("admin", "teacher")
def attendance_page():
    today = date.today().isoformat()
    selected = request.args.get("date", today)
    try:
        selected = date.fromisoformat(selected).isoformat()
    except ValueError:
        selected = today
    if selected > today:
        selected = today

    db = get_db()
    rows = db.execute(
        """SELECT s.name, s.roll_number, s.branch, s.semester,
                  a.attendance_id, a.time
           FROM students s
           LEFT JOIN attendance a
                  ON a.student_id = s.student_id AND a.date = ? AND a.status = 'Present'
           WHERE date(s.created_at, 'localtime') <= ? OR a.attendance_id IS NOT NULL
           ORDER BY s.roll_number""",
        (selected, selected)).fetchall()
    db.close()

    records = []
    for r in rows:
        present = r["attendance_id"] is not None
        records.append({
            "name": r["name"], "roll_number": r["roll_number"],
            "branch": r["branch"], "semester": r["semester"],
            "status": "Present" if present else "Absent",
            "time": nice_time(r["time"]) if present else "-",
        })

    present_count = sum(1 for r in records if r["status"] == "Present")
    return render_template(
        "attendance_records.html", active_page="records",
        records=records, selected=selected, today=today,
        selected_label=nice_date(selected),
        present_count=present_count, absent_count=len(records) - present_count,
        branches=sorted({r["branch"] for r in records}))


@app.route("/admin/reports")
@login_required("admin", "teacher")
def reports_page():
    data = report_service.build_report(request.args.get("month", ""))
    return render_template("reports.html", active_page="reports", data=data)


# ---------- Student page ----------
@app.route("/student/dashboard")
@login_required("student")
def student_dashboard():
    db = get_db()
    student = db.execute(
        """SELECT student_id, name, roll_number, branch, semester, email, parent_phone,
                  consent_status, (face_encoding IS NOT NULL) AS has_face,
                  date(created_at, 'localtime') AS joined
           FROM students WHERE student_id = ?""",
        (session.get("student_id"),)).fetchone()

    if student is None:
        db.close()
        session.clear()
        return redirect(url_for("login"))

    days = db.execute(
        """SELECT d.date, a.time
           FROM (SELECT DISTINCT date FROM attendance WHERE date >= ?) d
           LEFT JOIN attendance a
                  ON a.date = d.date AND a.student_id = ? AND a.status = 'Present'
           ORDER BY d.date DESC""",
        (student["joined"], student["student_id"])).fetchall()
    db.close()

    total_classes = len(days)
    attended = sum(1 for d in days if d["time"])
    percent = round(attended / total_classes * 100) if total_classes else 0

    history = [{
        "date": nice_date(d["date"]),
        "time": nice_time(d["time"]) if d["time"] else "-",
        "status": "Present" if d["time"] else "Absent",
    } for d in days[:60]]

    return render_template(
        "student_dashboard.html", student=student,
        total_classes=total_classes, attended=attended,
        absent=total_classes - attended, percent=percent,
        low=(total_classes > 0 and percent < LOW_ATTENDANCE),
        low_limit=LOW_ATTENDANCE, history=history)


# ---------- Login API ----------
@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    role = str(data.get("role", ""))
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))

    if not username or not password:
        return jsonify(success=False, message="Please enter both username and password."), 400
    if role not in ("admin", "teacher", "student"):
        return jsonify(success=False, message="Choose Admin, Teacher or Student."), 400

    if role == "student":
        username = username.upper()
    elif role == "teacher":
        username = username.lower()

    key = "%s|%s|%s" % (request.remote_addr, role, username.lower())
    wait = security_service.lock_remaining(key)
    if wait:
        return jsonify(success=False,
                       message="Too many wrong attempts. Try again in %d minute(s)." % ((wait + 59) // 60)), 429

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE username = ? AND role = ?",
                      (username, role)).fetchone()
    display = "Admin"
    if user is not None and role == "teacher":
        t = db.execute("SELECT name FROM teachers WHERE teacher_id = ?",
                       (user["teacher_id"],)).fetchone()
        display = t["name"] if t else "Teacher"
    db.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        if security_service.register_failure(key):
            security_service.audit(username, "login_locked", "role: %s, too many wrong passwords" % role)
        return jsonify(success=False, message="Wrong username or password."), 401

    security_service.clear_failures(key)
    must_change = bool(user["must_change_password"]) or (
        role == "admin" and password == config.ADMIN_PASSWORD)

    session.clear()
    session.permanent = True
    session["role"] = role
    session["username"] = user["username"]
    session["user_id"] = user["user_id"]
    session["display_name"] = user["username"] if role == "student" else display
    session["must_change"] = must_change
    if role == "student":
        session["student_id"] = user["student_id"]
    if role == "teacher":
        session["teacher_id"] = user["teacher_id"]

    security_service.audit(user["username"], "login", "role: %s" % role)
    return jsonify(success=True, redirect="/account" if must_change else HOME_FOR_ROLE[role])


# ---------- Change password (every role) ----------
@app.route("/api/change-password", methods=["POST"])
@api_roles("admin", "teacher", "student")
def api_change_password():
    data = request.get_json(silent=True) or {}
    current = str(data.get("current_password", ""))
    new = str(data.get("new_password", ""))
    confirm = str(data.get("confirm_password", ""))

    key = "chg|%s" % session.get("user_id")
    wait = security_service.lock_remaining(key)
    if wait:
        return jsonify(success=False,
                       message="Too many wrong attempts. Try again in %d minute(s)." % ((wait + 59) // 60)), 429

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE user_id = ?", (session.get("user_id"),)).fetchone()
    if user is None or not check_password_hash(user["password_hash"], current):
        db.close()
        security_service.register_failure(key)
        return jsonify(success=False, message="Your current password is wrong."), 400
    if new != confirm:
        db.close()
        return jsonify(success=False, message="The new passwords do not match."), 400
    if new == current:
        db.close()
        return jsonify(success=False, message="The new password must be different from the old one."), 400
    problem = security_service.check_new_password(new, user["username"])
    if problem:
        db.close()
        return jsonify(success=False, message=problem), 400

    new_hash = generate_password_hash(new)
    db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE user_id = ?",
               (new_hash, user["user_id"]))
    if user["role"] == "teacher":
        db.execute("UPDATE teachers SET password = ? WHERE teacher_id = ?",
                   (new_hash, user["teacher_id"]))
    db.commit()
    db.close()

    security_service.clear_failures(key)
    session["must_change"] = False
    security_service.audit(user["username"], "password_changed", "role: %s" % user["role"])
    return jsonify(success=True, message="Password changed successfully.")


# ---------- Privacy actions ----------
def apply_privacy_action(student_id, action, actor):
    """delete_face, withdraw or grant. Returns (ok, message)."""
    db = get_db()
    try:
        s = db.execute("SELECT name, roll_number FROM students WHERE student_id = ?",
                       (student_id,)).fetchone()
        if s is None:
            return False, "Student not found."

        if action == "delete_face":
            db.execute("UPDATE students SET face_encoding = NULL WHERE student_id = ?", (student_id,))
            message = "Facial data deleted."
        elif action == "withdraw":
            db.execute("UPDATE students SET face_encoding = NULL, consent_status = 0, "
                       "consent_date = NULL WHERE student_id = ?", (student_id,))
            message = "Consent withdrawn and facial data deleted."
        else:   # grant
            db.execute("UPDATE students SET consent_status = 1, consent_date = ? WHERE student_id = ?",
                       (datetime.now().isoformat(timespec="seconds"), student_id))
            message = "Consent recorded."
        db.commit()
    finally:
        db.close()

    security_service.audit(actor, "privacy_" + action, "%s (%s)" % (s["roll_number"], s["name"]))
    return True, message


@app.route("/api/students/<int:student_id>/privacy", methods=["POST"])
@admin_api
def api_student_privacy(student_id):
    action = (request.get_json(silent=True) or {}).get("action")
    if action not in ("delete_face", "withdraw", "grant"):
        return jsonify(success=False, message="Unknown action."), 400
    ok, message = apply_privacy_action(student_id, action, session["username"])
    return jsonify(success=ok, message=message), (200 if ok else 404)


@app.route("/api/me/privacy", methods=["POST"])
@api_roles("student")
def api_my_privacy():
    action = (request.get_json(silent=True) or {}).get("action")
    if action not in ("delete_face", "withdraw"):
        return jsonify(success=False, message="Unknown action."), 400
    ok, message = apply_privacy_action(session.get("student_id"), action,
                                       "student:" + session["username"])
    return jsonify(success=ok, message=message), (200 if ok else 404)


# ---------- Student APIs ----------
@app.route("/api/students", methods=["POST"])
@admin_api
def api_add_student():
    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "")).strip()
    roll = str(data.get("roll_number", "")).strip().upper()
    branch = str(data.get("branch", "")).strip()
    semester = str(data.get("semester", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    phone = re.sub(r"[\s-]", "", str(data.get("parent_phone", "")))
    consent = data.get("consent") is True

    if len(name) < 2 or len(name) > 80:
        return jsonify(success=False, message="Enter the student's full name."), 400
    if not re.fullmatch(r"[A-Z0-9._/-]{2,20}", roll):
        return jsonify(success=False, message="Roll number may contain only letters, numbers and . _ / -"), 400
    if branch not in BRANCHES:
        return jsonify(success=False, message="Please choose a valid branch."), 400
    if semester not in SEMESTERS:
        return jsonify(success=False, message="Please choose a valid semester."), 400
    if not EMAIL_RE.match(email) or len(email) > 120:
        return jsonify(success=False, message="Enter a valid email address."), 400
    if not PHONE_RE.match(phone):
        return jsonify(success=False, message="Parent phone must be a 10-digit mobile number."), 400
    if not consent:
        return jsonify(success=False, message="Consent is required before registering a student."), 400

    temp_password = make_temp_password()
    now = datetime.now().isoformat(timespec="seconds")

    db = get_db()
    try:
        cur = db.execute(
            """INSERT INTO students
               (name, roll_number, branch, semester, email, parent_phone,
                consent_status, consent_date)
               VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
            (name, roll, branch, semester, email, phone, now))
        db.execute(
            "INSERT INTO users (username, password_hash, role, student_id, must_change_password) "
            "VALUES (?, ?, 'student', ?, 1)",
            (roll, generate_password_hash(temp_password), cur.lastrowid))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify(success=False, message="A student with this roll number already exists."), 409
    finally:
        db.close()

    security_service.audit(session["username"], "student_registered", "%s (%s)" % (roll, name))
    return jsonify(success=True, message="Student registered successfully.",
                   username=roll, temp_password=temp_password), 201


@app.route("/api/students/<int:student_id>", methods=["DELETE"])
@admin_api
def api_delete_student(student_id):
    db = get_db()
    s = db.execute("SELECT name, roll_number FROM students WHERE student_id = ?",
                   (student_id,)).fetchone()
    if s is None:
        db.close()
        return jsonify(success=False, message="Student not found."), 404
    db.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
    db.commit()
    db.close()

    security_service.audit(session["username"], "student_deleted", "%s (%s)" % (s["roll_number"], s["name"]))
    return jsonify(success=True, message="Student and all related data deleted.")


# ---------- Teacher APIs ----------
@app.route("/api/teachers", methods=["POST"])
@admin_api
def api_add_teacher():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()

    if len(name) < 2 or len(name) > 80:
        return jsonify(success=False, message="Enter the teacher's full name."), 400
    if not EMAIL_RE.match(email) or len(email) > 120:
        return jsonify(success=False, message="Enter a valid email address."), 400

    temp_password = make_temp_password()
    pw_hash = generate_password_hash(temp_password)

    db = get_db()
    try:
        cur = db.execute("INSERT INTO teachers (name, email, password) VALUES (?, ?, ?)",
                         (name, email, pw_hash))
        db.execute("INSERT INTO users (username, password_hash, role, teacher_id, must_change_password) "
                   "VALUES (?, ?, 'teacher', ?, 1)", (email, pw_hash, cur.lastrowid))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify(success=False, message="A teacher with this email already exists."), 409
    finally:
        db.close()

    security_service.audit(session["username"], "teacher_added", "%s (%s)" % (email, name))
    return jsonify(success=True, username=email, temp_password=temp_password), 201


@app.route("/api/teachers/<int:teacher_id>", methods=["DELETE"])
@admin_api
def api_delete_teacher(teacher_id):
    db = get_db()
    t = db.execute("SELECT name, email FROM teachers WHERE teacher_id = ?", (teacher_id,)).fetchone()
    if t is None:
        db.close()
        return jsonify(success=False, message="Teacher not found."), 404
    db.execute("DELETE FROM teachers WHERE teacher_id = ?", (teacher_id,))
    db.commit()
    db.close()

    security_service.audit(session["username"], "teacher_deleted", "%s (%s)" % (t["email"], t["name"]))
    return jsonify(success=True, message="Teacher deleted.")


# ---------- Notifications ----------
@app.route("/admin/notifications")
@login_required("admin")
def notifications_page():
    today = date.today().isoformat()
    selected = request.args.get("date", today)
    try:
        selected = date.fromisoformat(selected).isoformat()
    except ValueError:
        selected = today
    if selected > today:
        selected = today

    return render_template(
        "notifications.html", active_page="notifications",
        selected=selected, today=today, selected_label=nice_date(selected),
        absentees=notification_service.get_absentees(selected),
        log=notification_service.recent_log(30),
        state=notification_service.status())


@app.route("/api/notifications/send", methods=["POST"])
@admin_api
def api_send_notifications():
    data = request.get_json(silent=True) or {}

    try:
        chosen = date.fromisoformat(str(data.get("date", "")))
    except ValueError:
        return jsonify(success=False, message="Choose a valid date."), 400
    if chosen > date.today():
        return jsonify(success=False, message="You cannot notify for a future date."), 400

    channels = data.get("channels")
    if (not isinstance(channels, list) or not channels
            or any(c not in ("email", "sms") for c in channels)):
        return jsonify(success=False, message="Choose email, SMS or both."), 400
    channels = sorted(set(channels))

    result = notification_service.notify_absentees(chosen.isoformat(), channels)
    return jsonify(success=True, **result)


@app.route("/api/notifications/test-email", methods=["POST"])
@admin_api
def api_test_email():
    data = request.get_json(silent=True) or {}
    to = str(data.get("to", "")).strip().lower()
    if not EMAIL_RE.match(to) or len(to) > 120:
        return jsonify(success=False, message="Enter a valid email address."), 400

    mode, error = notification_service.send_test_email(to)
    if mode == "failed":
        return jsonify(success=False, message="Email failed: " + error), 502
    return jsonify(success=True, mode=mode)

# ---------- Admin resets a student or teacher password ----------
@app.route("/api/users/reset-password", methods=["POST"])
@admin_api
def api_reset_password():
    data = request.get_json(silent=True) or {}
    kind = data.get("kind")
    try:
        ident = int(data.get("id"))
    except (TypeError, ValueError):
        return jsonify(success=False, message="Invalid request."), 400

    db = get_db()
    if kind == "student":
        user = db.execute("SELECT user_id, username FROM users WHERE role = 'student' AND student_id = ?",
                          (ident,)).fetchone()
    elif kind == "teacher":
        user = db.execute("SELECT user_id, username FROM users WHERE role = 'teacher' AND teacher_id = ?",
                          (ident,)).fetchone()
    else:
        db.close()
        return jsonify(success=False, message="Invalid request."), 400

    if user is None:
        db.close()
        return jsonify(success=False, message="User not found."), 404

    temp_password = make_temp_password()
    new_hash = generate_password_hash(temp_password)
    db.execute("UPDATE users SET password_hash = ?, must_change_password = 1 WHERE user_id = ?",
               (new_hash, user["user_id"]))
    if kind == "teacher":
        db.execute("UPDATE teachers SET password = ? WHERE teacher_id = ?", (new_hash, ident))
    db.commit()
    db.close()

    # Also clear any login lock for this account
    security_service.clear_failures("%s|%s|%s" % (request.remote_addr, kind, user["username"].lower()))
    security_service.audit(session["username"], "password_reset", "%s: %s" % (kind, user["username"]))
    return jsonify(success=True, username=user["username"], temp_password=temp_password)
# ---------- Start the server ----------
if __name__ == "__main__":
    app.run(debug=False)

