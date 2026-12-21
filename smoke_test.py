# ===== SmartAttend smoke test (uses a temporary database, your data is safe) =====
import os, shutil, tempfile

import database
tmp = tempfile.mkdtemp()
database.DB_PATH = os.path.join(tmp, "test.db")      # must be set BEFORE importing app

import app as smart
from database import get_db
from services import attendance_service

flask_app = smart.app
results = []


def check(name, condition):
    results.append(bool(condition))
    print(("PASS  " if condition else "FAIL  ") + name)


def login(client, role, username, password):
    return client.post("/api/login", json={"role": role, "username": username, "password": password})


def change_pw(client, current, new):
    return client.post("/api/change-password", json={
        "current_password": current, "new_password": new, "confirm_password": new})


try:
    admin = flask_app.test_client()
    student = flask_app.test_client()
    teacher = flask_app.test_client()
    anon = flask_app.test_client()

    # ---- public pages and protection ----
    check("Home page opens", anon.get("/").status_code == 200)
    check("Login page opens", anon.get("/login").status_code == 200)
    check("Dashboard is protected", anon.get("/admin/dashboard").status_code == 302)
    check("API is protected", anon.post("/api/students", json={}).status_code == 401)

    # ---- admin login and forced password change ----
    check("Wrong admin password rejected", login(admin, "admin", "admin", "wrong").status_code == 401)
    r = login(admin, "admin", "admin", "Admin@123")
    check("Default admin login goes to /account", r.get_json().get("redirect") == "/account")
    check("Admin blocked until password changed", admin.get("/admin/students").status_code == 302)
    check("Weak new password refused", change_pw(admin, "Admin@123", "12345678").status_code == 400)
    check("Good new password accepted", change_pw(admin, "Admin@123", "Smart@2026x").status_code == 200)
    r = login(admin, "admin", "admin", "Smart@2026x")
    check("Login with new password works", r.get_json().get("redirect") == "/admin/dashboard")
    check("Old password no longer works", login(anon, "admin", "admin", "Admin@123").status_code == 401)

    for path in ["/admin/dashboard", "/admin/register-student", "/admin/students",
                 "/admin/attendance", "/admin/reports", "/admin/notifications",
                 "/admin/teachers", "/admin/privacy", "/admin/take-attendance", "/account"]:
        check("Admin page opens: " + path, admin.get(path).status_code == 200)

    # ---- student registration ----
    good = {"name": "Test Student", "roll_number": "T101", "branch": "BCA", "semester": "3",
            "email": "t101@example.com", "parent_phone": "9876543210", "consent": True}
    r = admin.post("/api/students", json=good)
    check("Student registered", r.status_code == 201)
    temp = r.get_json().get("temp_password", "")
    check("Duplicate roll number refused", admin.post("/api/students", json=good).status_code == 409)
    check("Bad phone refused", admin.post("/api/students", json=dict(good, roll_number="T102", parent_phone="123")).status_code == 400)
    check("Missing consent refused", admin.post("/api/students", json=dict(good, roll_number="T103", consent=False)).status_code == 400)
    check("Other site (bad Origin) blocked",
          admin.post("/api/students", json=good, headers={"Origin": "https://evil.example"}).status_code == 403)

    # ---- attendance and duplicate prevention ----
    db = get_db()
    sid = db.execute("SELECT student_id FROM students WHERE roll_number='T101'").fetchone()[0]
    db.close()
    check("Attendance marked first time", attendance_service.mark_present(sid)[0] == "marked")
    check("Second scan says already marked", attendance_service.mark_present(sid)[0] == "already")
    db = get_db()
    count = db.execute("SELECT COUNT(*) FROM attendance WHERE student_id=?", (sid,)).fetchone()[0]
    db.close()
    check("Only one attendance row for today", count == 1)

    # ---- student login and role limits ----
    r = login(student, "student", "t101", temp)
    check("Student login works (roll number in lowercase)", r.status_code == 200)
    check("Student forced to change password", r.get_json().get("redirect") == "/account")
    check("Student password changed", change_pw(student, temp, "Stud@2026x").status_code == 200)
    login(student, "student", "T101", "Stud@2026x")
    check("Student dashboard opens", student.get("/student/dashboard").status_code == 200)
    check("Student cannot open admin pages", student.get("/admin/students").status_code == 302)
    check("Student cannot use admin API", student.post("/api/students", json=good).status_code == 401)
    check("Student cannot open reports", student.get("/admin/reports").status_code == 302)

    # ---- privacy actions ----
    db = get_db()
    db.execute("UPDATE students SET face_encoding = ? WHERE student_id = ?", (b"x" * 64, sid))
    db.commit(); db.close()
    check("Delete face data works", admin.post("/api/students/%d/privacy" % sid, json={"action": "delete_face"}).status_code == 200)
    db = get_db()
    row = db.execute("SELECT face_encoding, consent_status FROM students WHERE student_id=?", (sid,)).fetchone()
    db.close()
    check("Face data really removed", row["face_encoding"] is None and row["consent_status"] == 1)
    check("Withdraw consent works", admin.post("/api/students/%d/privacy" % sid, json={"action": "withdraw"}).status_code == 200)
    db = get_db()
    row = db.execute("SELECT consent_status FROM students WHERE student_id=?", (sid,)).fetchone()
    db.close()
    check("Consent really withdrawn", row["consent_status"] == 0)
    check("Record consent works", admin.post("/api/students/%d/privacy" % sid, json={"action": "grant"}).status_code == 200)
    check("Student can withdraw own consent", student.post("/api/me/privacy", json={"action": "withdraw"}).status_code == 200)

    # ---- teacher ----
    r = admin.post("/api/teachers", json={"name": "Test Teacher", "email": "teach@example.com"})
    check("Teacher added", r.status_code == 201)
    tpass = r.get_json().get("temp_password", "")
    check("Duplicate teacher email refused", admin.post("/api/teachers", json={"name": "X Y", "email": "teach@example.com"}).status_code == 409)
    check("Teacher login works", login(teacher, "teacher", "teach@example.com", tpass).status_code == 200)
    check("Teacher password changed", change_pw(teacher, tpass, "Teach@2026x").status_code == 200)
    login(teacher, "teacher", "teach@example.com", "Teach@2026x")
    check("Teacher dashboard opens", teacher.get("/teacher/dashboard").status_code == 200)
    check("Teacher can view attendance", teacher.get("/admin/attendance").status_code == 200)
    check("Teacher can view reports", teacher.get("/admin/reports").status_code == 200)
    check("Teacher cannot open students page", teacher.get("/admin/students").status_code == 302)
    check("Teacher cannot open privacy page", teacher.get("/admin/privacy").status_code == 302)
    check("Teacher cannot add teachers", teacher.post("/api/teachers", json={"name": "A B", "email": "a@b.co"}).status_code == 401)
    db = get_db()
    tid = db.execute("SELECT teacher_id FROM teachers WHERE email='teach@example.com'").fetchone()[0]
    db.close()
    check("Admin deletes teacher", admin.delete("/api/teachers/%d" % tid).status_code == 200)
    check("Deleted teacher loses access at once", teacher.get("/teacher/dashboard").status_code == 302)

    # ---- notifications (demo mode) ----
    r = admin.post("/api/notifications/send", json={"date": __import__("datetime").date.today().isoformat(), "channels": ["email", "sms"]})
    check("Notifications run in demo mode", r.status_code == 200 and r.get_json().get("success"))

    # ---- lockout and headers ----
    last = None
    for _ in range(6):
        last = login(anon, "student", "FAKE1", "nope")
    check("Lockout after 5 wrong passwords", last.status_code == 429)
    check("Security headers present", anon.get("/").headers.get("X-Frame-Options") == "DENY")

    # ---- audit log and deletion ----
    db = get_db()
    audit_rows = db.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    leaked = db.execute("SELECT COUNT(*) FROM audit_log WHERE detail LIKE '%Smart@%' OR detail LIKE '%Stud@%'").fetchone()[0]
    db.close()
    check("Audit log has entries", audit_rows > 0)
    check("Audit log holds no passwords", leaked == 0)
    check("Delete student works", admin.delete("/api/students/%d" % sid).status_code == 200)
    db = get_db()
    gone = db.execute("SELECT COUNT(*) FROM users WHERE username='T101'").fetchone()[0]
    left = db.execute("SELECT COUNT(*) FROM attendance WHERE student_id=?", (sid,)).fetchone()[0]
    db.close()
    check("Deleting a student removes login and attendance", gone == 0 and left == 0)

finally:
    shutil.rmtree(tmp, ignore_errors=True)

passed = sum(results)
print("\n%d of %d checks passed." % (passed, len(results)))
print("ALL GOOD" if passed == len(results) else "Some checks FAILED. Paste the FAIL lines to Claude.")
