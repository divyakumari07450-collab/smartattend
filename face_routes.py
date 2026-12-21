# ===== SmartAttend - Face registration routes =====
import re
import time

from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for

from database import get_db
from services import attendance_service
# If the face libraries are missing, the website still starts and shows a clear message.
try:
    from services import face_service
    FACE_READY = True
except Exception as error:
    FACE_READY = False
    print("WARNING: face libraries could not be loaded:", error)

face_bp = Blueprint("face", __name__)

MOBILE_RE = re.compile(
    r"Mobi|Android|iPhone|iPad|iPod|Tablet|Silk|Kindle|PlayBook|BlackBerry|IEMobile|Opera Mini",
    re.IGNORECASE,
)
MIN_FRAMES = 3
MAX_FRAMES = 8


def is_laptop_or_desktop():
    """Server-side device check using the browser's User-Agent text."""
    return MOBILE_RE.search(request.headers.get("User-Agent", "")) is None


@face_bp.app_errorhandler(413)
def too_large(error):
    return jsonify(success=False, message="The upload was too large. Please try again."), 413


# ---------- Page ----------
@face_bp.route("/admin/students/<int:student_id>/face")
def register_face_page(student_id):
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    db = get_db()
    student = db.execute(
        """SELECT student_id, name, roll_number, branch, semester,
                  consent_status, consent_date,
                  (face_encoding IS NOT NULL) AS has_face
           FROM students WHERE student_id = ?""",
        (student_id,),
    ).fetchone()
    db.close()

    if student is None:
        return redirect(url_for("students_page"))

    return render_template(
        "register_face.html",
        active_page="students",
        student=student,
        blocked=not is_laptop_or_desktop(),
        face_ready=FACE_READY,
    )


# ---------- API: save the face encodings ----------
@face_bp.route("/api/students/<int:student_id>/face", methods=["POST"])
def api_register_face(student_id):
    if session.get("role") != "admin":
        return jsonify(success=False, message="Please log in as admin."), 401
    if not is_laptop_or_desktop():
        return jsonify(success=False,
                       message="Face scanning is available only on a laptop or desktop computer."), 403
    if not FACE_READY:
        return jsonify(success=False,
                       message="Face libraries are not installed. Finish Phase 7A first."), 503

    data = request.get_json(silent=True) or {}
    frames = data.get("frames")
    if not isinstance(frames, list) or not (MIN_FRAMES <= len(frames) <= MAX_FRAMES):
        return jsonify(success=False, message="Please capture all the photos again."), 400

    db = get_db()
    try:
        student = db.execute(
            "SELECT student_id, consent_status FROM students WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        if student is None:
            return jsonify(success=False, message="Student not found."), 404
        if not student["consent_status"]:
            return jsonify(success=False, message="This student has not given consent."), 403

        # 1. Convert each frame into an encoding (the picture is thrown away)
        encodings = []
        for number, frame in enumerate(frames, start=1):
            try:
                image = face_service.decode_image(frame)
            except ValueError:
                return jsonify(success=False, message="Photo %d could not be read. Try again." % number), 400

            status, encoding = face_service.encode_single_face(image)
            if status == "none":
                return jsonify(success=False,
                               message="No face found in photo %d. Sit closer, face the camera and use good light." % number), 422
            if status == "many":
                return jsonify(success=False,
                               message="More than one face found in photo %d. Only the student should be in front of the camera." % number), 422
            encodings.append(encoding)

        # 2. All frames must show the same person
        if not face_service.all_similar(encodings):
            return jsonify(success=False,
                           message="The photos do not look like the same person. Please try again."), 422

        # 3. Refuse a face that is already registered for a different student
        others = db.execute(
            """SELECT name, roll_number, face_encoding FROM students
               WHERE face_encoding IS NOT NULL AND student_id != ?""",
            (student_id,),
        ).fetchall()
        for other in others:
            known = face_service.bytes_to_encodings(other["face_encoding"])
            if face_service.matches_any(known, encodings, face_service.DUPLICATE_TOLERANCE):
                return jsonify(success=False,
                               message="This face is already registered for %s (%s)." % (other["name"], other["roll_number"])), 409

        # 4. Save the numbers only
        db.execute(
            "UPDATE students SET face_encoding = ? WHERE student_id = ?",
            (face_service.encodings_to_bytes(encodings), student_id),
        )
        db.commit()
    finally:
        db.close()

    return jsonify(success=True,
                   message="Face registered successfully. Only numbers were saved, no photo.")
# ---------- Take Attendance page (recognition only, nothing is saved) ----------
@face_bp.route("/admin/take-attendance")
def take_attendance_page():
    if session.get("role") != "admin":
        return redirect(url_for("login"))
    return render_template(
        "take_attendance.html",
        active_page="attendance",
        blocked=not is_laptop_or_desktop(),
        face_ready=FACE_READY,
    )


@face_bp.route("/api/recognize", methods=["POST"])
def api_recognize():
    if session.get("role") != "admin":
        return jsonify(success=False, message="Please log in as admin."), 401
    if not is_laptop_or_desktop():
        return jsonify(success=False,
                       message="Face scanning is available only on a laptop or desktop computer."), 403
    if not FACE_READY:
        return jsonify(success=False, message="Face libraries are not installed."), 503

    data = request.get_json(silent=True) or {}
    try:
        image = face_service.decode_image(data.get("frame"))
    except ValueError:
        return jsonify(success=False, message="The picture could not be read."), 400

    status, encoding = face_service.encode_single_face(image)
    if status == "none":
        return jsonify(success=True, result="no_face")
    if status == "many":
        return jsonify(success=True, result="many_faces")

    db = get_db()
    rows = db.execute(
        """SELECT student_id, name, roll_number, branch, semester, face_encoding
           FROM students WHERE face_encoding IS NOT NULL AND consent_status = 1"""
    ).fetchall()
    db.close()

    if not rows:
        return jsonify(success=True, result="no_registered")

    people = [{
        "student_id": r["student_id"], "name": r["name"],
        "roll_number": r["roll_number"], "branch": r["branch"],
        "semester": r["semester"],
        "known": face_service.bytes_to_encodings(r["face_encoding"]),
    } for r in rows]

    person = face_service.find_best_match(encoding, people)
    if person is None:
        return jsonify(success=True, result="unknown")

    return jsonify(success=True, result="match", name=person["name"],
                   roll_number=person["roll_number"], branch=person["branch"],
                   semester=person["semester"])

# ---------- Phase 8: liveness (blink) ----------
@face_bp.route("/api/liveness/start", methods=["POST"])
def api_liveness_start():
    if session.get("role") != "admin":
        return jsonify(success=False, message="Please log in as admin."), 401
    if not is_laptop_or_desktop():
        return jsonify(success=False,
                       message="Face scanning is available only on a laptop or desktop computer."), 403
    if not FACE_READY:
        return jsonify(success=False, message="Face libraries are not installed."), 503

    # The server remembers when the blink test began (the browser cannot fake this)
    session["live_started"] = time.time()
    session.pop("liveness", None)
    return jsonify(success=True)


@face_bp.route("/api/liveness/verify", methods=["POST"])
def api_liveness_verify():
    if session.get("role") != "admin":
        return jsonify(success=False, message="Please log in as admin."), 401
    if not is_laptop_or_desktop():
        return jsonify(success=False,
                       message="Face scanning is available only on a laptop or desktop computer."), 403
    if not FACE_READY:
        return jsonify(success=False, message="Face libraries are not installed."), 503

    # One test per start request; it must have lasted at least 2 seconds
    started = session.pop("live_started", None)
    if started is None or not (2.0 <= time.time() - started <= 90):
        return jsonify(success=True, result="expired")

    data = request.get_json(silent=True) or {}
    frames = data.get("frames")
    if not isinstance(frames, list) or not (12 <= len(frames) <= 40):
        return jsonify(success=False, message="The blink pictures were not received properly."), 400

    images = []
    for frame in frames:
        try:
            images.append(face_service.decode_image(frame))
        except ValueError:
            return jsonify(success=False, message="A picture could not be read."), 400

    analysis = face_service.analyse_burst(images)
    if analysis["status"] != "ok":
        return jsonify(success=True, result=analysis["status"])

    # Who is it? Every checked frame must match the same registered student
    db = get_db()
    rows = db.execute(
        """SELECT student_id, name, roll_number, branch, semester, face_encoding
           FROM students WHERE face_encoding IS NOT NULL AND consent_status = 1"""
    ).fetchall()
    db.close()

    if not rows:
        return jsonify(success=True, result="no_registered")

    people = [{
        "student_id": r["student_id"], "name": r["name"],
        "roll_number": r["roll_number"], "branch": r["branch"],
        "semester": r["semester"],
        "known": face_service.bytes_to_encodings(r["face_encoding"]),
    } for r in rows]

    matches = [face_service.find_best_match(enc, people) for enc in analysis["encodings"]]
    if any(m is None for m in matches) or len({m["student_id"] for m in matches}) != 1:
        return jsonify(success=True, result="unknown")

        matches = [face_service.find_best_match(enc, people) for enc in analysis["encodings"]]
    if any(m is None for m in matches) or len({m["student_id"] for m in matches}) != 1:
        return jsonify(success=True, result="unknown")

    person = matches[0]

    # Blink test passed and the face matched, so save attendance (once per day)
    outcome, marked_time = attendance_service.mark_present(person["student_id"])

    return jsonify(success=True, result="verified", attendance=outcome, time=marked_time,
                   name=person["name"], roll_number=person["roll_number"],
                   branch=person["branch"], semester=person["semester"])