# ===== SmartAttend - Attendance service =====
import sqlite3
from datetime import datetime

from database import get_db


def mark_present(student_id):
    """Save today's attendance once.
    Returns ("marked", time) or ("already", time)."""
    now = datetime.now()
    today = now.date().isoformat()          # example: 2026-11-14
    now_time = now.strftime("%H:%M:%S")

    db = get_db()
    try:
        existing = db.execute(
            "SELECT attendance_id, time, status FROM attendance WHERE student_id = ? AND date = ?",
            (student_id, today),
        ).fetchone()

        if existing is not None:
            if existing["status"] == "Present":
                return "already", existing["time"]
            # An "Absent" record exists (added by Phase 10): the student came late
            db.execute(
                "UPDATE attendance SET status = 'Present', time = ? WHERE attendance_id = ?",
                (now_time, existing["attendance_id"]),
            )
            db.commit()
            return "marked", now_time

        try:
            db.execute(
                "INSERT INTO attendance (student_id, date, time, status) VALUES (?, ?, ?, 'Present')",
                (student_id, today, now_time),
            )
            db.commit()
        except sqlite3.IntegrityError:
            # Two scans at the same moment: the database UNIQUE rule stopped the second one
            db.rollback()
            row = db.execute(
                "SELECT time FROM attendance WHERE student_id = ? AND date = ?",
                (student_id, today),
            ).fetchone()
            return "already", (row["time"] if row else now_time)

        return "marked", now_time
    finally:
        db.close()
        