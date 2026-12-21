# ===== SmartAttend - Security service =====
import re
import time

import config
from database import get_db

MAX_FAILS = 5
LOCK_SECONDS = 300
COMMON_PASSWORDS = {"password1", "password123", "qwerty123", "admin123",
                    "admin@123", "welcome1", "abcd1234", "iloveyou1"}


# ---------- Database additions (safe to run every start) ----------
def ensure_schema():
    db = get_db()
    db.execute("""CREATE TABLE IF NOT EXISTS audit_log (
        log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        actor      TEXT NOT NULL,
        action     TEXT NOT NULL,
        detail     TEXT
    )""")
    columns = [r["name"] for r in db.execute("PRAGMA table_info(users)")]
    if "must_change_password" not in columns:
        db.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
    db.commit()
    db.close()


# ---------- Audit log (never put passwords or face data here) ----------
def audit(actor, action, detail=""):
    db = get_db()
    try:
        db.execute("INSERT INTO audit_log (actor, action, detail) VALUES (?, ?, ?)",
                   (str(actor)[:80], str(action)[:60], str(detail)[:200]))
        db.commit()
    finally:
        db.close()


def recent_audit(limit=30):
    db = get_db()
    rows = db.execute("SELECT created_at, actor, action, detail FROM audit_log "
                      "ORDER BY log_id DESC LIMIT ?", (limit,)).fetchall()
    db.close()
    return rows


# ---------- Password rules ----------
def check_new_password(password, username):
    """Returns an error text, or None if the password is acceptable."""
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if len(password) > 128:
        return "Password is too long (maximum 128 characters)."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Use at least one letter and one number."
    if password.lower() == str(username).lower():
        return "Password cannot be the same as your username."
    if password.lower() in COMMON_PASSWORDS or password == config.ADMIN_PASSWORD:
        return "That password is too common. Choose a different one."
    return None


# ---------- Login lockout (kept in memory, resets when the server restarts) ----------
_FAILS = {}


def lock_remaining(key):
    """Seconds left on a lock, or 0."""
    record = _FAILS.get(key)
    if not record:
        return 0
    _count, until = record
    left = until - time.time()
    return int(left) + 1 if left > 0 else 0


def register_failure(key):
    """Returns True if this failure just locked the account."""
    now = time.time()
    count, until = _FAILS.get(key, (0, 0))
    if until and until <= now:
        count, until = 0, 0               # an old lock expired, start again
    count += 1
    locked = count >= MAX_FAILS
    _FAILS[key] = (count, now + LOCK_SECONDS if locked else 0)
    if len(_FAILS) > 2000:                # keep memory small
        _FAILS.clear()
    return locked


def clear_failures(key):
    _FAILS.pop(key, None)
    