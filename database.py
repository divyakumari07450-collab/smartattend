# ===== SmartAttend - Database setup =====
import os
import sqlite3

from werkzeug.security import generate_password_hash

import config

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "instance", "smartattend.db")


def get_db():
    """Open a connection to the database. Remember to close it after use."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row            # lets us use row["name"]
    conn.execute("PRAGMA foreign_keys = ON")  # enforce links between tables
    return conn


def init_db():
    """Create the tables (if missing) and the first admin account."""
    conn = get_db()

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS students (
        student_id     INTEGER PRIMARY KEY AUTOINCREMENT,
        name           TEXT NOT NULL,
        roll_number    TEXT NOT NULL UNIQUE,
        branch         TEXT NOT NULL,
        semester       TEXT NOT NULL,
        email          TEXT NOT NULL,
        parent_phone   TEXT,
        face_encoding  BLOB,                        -- numbers only, never a photo
        consent_status INTEGER NOT NULL DEFAULT 0,  -- 0 = no consent, 1 = consent given
        consent_date   TEXT,
        created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS teachers (
        teacher_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT NOT NULL,
        email      TEXT NOT NULL UNIQUE,
        password   TEXT NOT NULL,                   -- stores a HASH, not the real password
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS users (
        user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
        username      TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role          TEXT NOT NULL CHECK (role IN ('admin', 'teacher', 'student')),
        student_id    INTEGER REFERENCES students(student_id) ON DELETE CASCADE,
        teacher_id    INTEGER REFERENCES teachers(teacher_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS attendance (
        attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id    INTEGER NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
        date          TEXT NOT NULL,                -- format: YYYY-MM-DD
        time          TEXT NOT NULL,                -- format: HH:MM:SS
        status        TEXT NOT NULL DEFAULT 'Present' CHECK (status IN ('Present', 'Absent')),
        UNIQUE (student_id, date)                   -- one record per student per day
    );

    CREATE TABLE IF NOT EXISTS notification_log (
        log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER REFERENCES students(student_id) ON DELETE SET NULL,
        channel    TEXT NOT NULL,                   -- 'email' or 'sms'
        recipient  TEXT NOT NULL,
        message    TEXT NOT NULL,
        mode       TEXT NOT NULL,                   -- 'sent' or 'simulated'
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # Create the first admin account only if no admin exists yet
    admin = conn.execute("SELECT user_id FROM users WHERE role = 'admin'").fetchone()
    if admin is None:
        conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
            (config.ADMIN_USERNAME, generate_password_hash(config.ADMIN_PASSWORD)),
        )
        print("First admin account created.")
        # Phase 10: remember which date a notification was about
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(notification_log)")]
    if "notify_date" not in columns:
        conn.execute("ALTER TABLE notification_log ADD COLUMN notify_date TEXT")
    conn.commit()
    conn.close()


# Run this file directly to create the database:  python database.py
if __name__ == "__main__":
    init_db()
    print("Database ready at:", DB_PATH)
    