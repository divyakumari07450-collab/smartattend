# ===== SmartAttend - Automatic absentee notifications (daily timer) =====
import threading
import time
from datetime import datetime

import config
from database import get_db
from services import notification_service, security_service

_started = False
_lock = threading.Lock()


def _send_time():
    try:
        hour, minute = config.AUTO_NOTIFY_TIME.split(":")
        hour, minute = int(hour), int(minute)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute
    except ValueError:
        pass
    return 17, 0


def _already_done(date_iso):
    db = get_db()
    row = db.execute("SELECT 1 FROM audit_log WHERE action = 'auto_notify' AND detail LIKE ?",
                     (date_iso + "%",)).fetchone()
    db.close()
    return row is not None


def _present_count(date_iso):
    db = get_db()
    count = db.execute("SELECT COUNT(*) FROM attendance WHERE date = ? AND status = 'Present'",
                       (date_iso,)).fetchone()[0]
    db.close()
    return count


def info():
    """Used by the Notifications page."""
    hour, minute = _send_time()
    today = datetime.now().date().isoformat()
    return {
        "enabled": config.AUTO_NOTIFY,
        "time": "%02d:%02d" % (hour, minute),
        "channels": ", ".join(config.AUTO_NOTIFY_CHANNELS),
        "done_today": _already_done(today),
    }


def run_once():
    """Send today's absentee notifications if it is time and they have not been sent."""
    now = datetime.now()
    hour, minute = _send_time()
    if (now.hour, now.minute) < (hour, minute):
        return                                        # not time yet

    today = now.date().isoformat()
    if _already_done(today):
        return

    if _present_count(today) == 0:
        # A holiday or no class: do not send, and do not check again today
        security_service.audit("system", "auto_notify", "%s skipped: no attendance recorded" % today)
        print("[auto-notify] %s skipped: nobody was marked present today." % today)
        return

    result = notification_service.notify_absentees(today, config.AUTO_NOTIFY_CHANNELS)
    detail = "%s absent: %d; %s" % (today, result["absent_count"], result["summary"])
    if result["error"]:
        detail += "; problem: " + result["error"]
    security_service.audit("system", "auto_notify", detail)
    print("[auto-notify] " + detail)


def _loop():
    while True:
        try:
            run_once()
        except Exception as error:                    # never let the timer die
            print("[auto-notify] error:", error)
        time.sleep(60)


def start():
    global _started
    if not config.AUTO_NOTIFY:
        print("[auto-notify] is off (AUTO_NOTIFY=off in .env).")
        return
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, daemon=True).start()
    print("[auto-notify] is on: absentees are notified at %02d:%02d (%s)."
          % (_send_time() + (", ".join(config.AUTO_NOTIFY_CHANNELS),)))
    