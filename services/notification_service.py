# ===== SmartAttend - Notification service (email and SMS) =====
import base64
import smtplib
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr

import config
from database import get_db


# ---------- Which mode are we in? ----------
def email_live():
    return config.NOTIFY_MODE == "live" and bool(
        config.EMAIL_HOST and config.EMAIL_USER and config.EMAIL_PASSWORD)


def sms_live():
    return config.NOTIFY_MODE == "live" and bool(
        config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_FROM)


def status():
    return {"mode": config.NOTIFY_MODE, "email_live": email_live(), "sms_live": sms_live()}


# ---------- Real sending ----------
def _send_email(to, subject, body):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((config.EMAIL_FROM_NAME, config.EMAIL_USER))
    msg["To"] = to
    msg.set_content(body)

    context = ssl.create_default_context()
    if config.EMAIL_PORT == 465:                      # SSL from the start
        with smtplib.SMTP_SSL(config.EMAIL_HOST, config.EMAIL_PORT,
                              context=context, timeout=20) as server:
            server.login(config.EMAIL_USER, config.EMAIL_PASSWORD)
            server.send_message(msg)
    else:                                             # port 587, STARTTLS
        with smtplib.SMTP(config.EMAIL_HOST, config.EMAIL_PORT, timeout=20) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(config.EMAIL_USER, config.EMAIL_PASSWORD)
            server.send_message(msg)
def _send_sms(to, body):
    url = "https://api.twilio.com/2010-04-01/Accounts/%s/Messages.json" % config.TWILIO_ACCOUNT_SID
    data = urllib.parse.urlencode({"To": to, "From": config.TWILIO_FROM, "Body": body}).encode()
    request = urllib.request.Request(url, data=data)
    token = base64.b64encode(
        ("%s:%s" % (config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)).encode()).decode()
    request.add_header("Authorization", "Basic " + token)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response.read()
    except urllib.error.HTTPError as e:
        try:
            import json
            info = json.loads(e.read().decode("utf-8", "ignore"))
            detail = "%s (Twilio code %s)" % (info.get("message", "no details"), info.get("code", "?"))
        except Exception:
            detail = "HTTP %s" % e.code
        raise RuntimeError("SMS refused by Twilio: " + detail)


def _short_error(error):
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return "Email login failed. Use the 16-character Google App Password (2-Step Verification must be on) and the same Gmail address."
    if isinstance(error, smtplib.SMTPServerDisconnected):
        return ("The mail server closed the connection. Your network, firewall or antivirus is probably "
                "blocking email. Try EMAIL_PORT=465 in .env, or use a mobile hotspot.")
    if isinstance(error, RuntimeError):
        return str(error)[:300]                      # Twilio's own reason
    if isinstance(error, urllib.error.URLError):
        return "Cannot reach the SMS service (api.twilio.com). Check your internet connection."
    if isinstance(error, (TimeoutError, ConnectionError, OSError)):
        return "Cannot reach the mail server. Your network is blocking email. Try a mobile hotspot or EMAIL_PORT=465."
    return (str(error) or error.__class__.__name__)[:200]
# ---------- Absentees and log ----------
def get_absentees(date_iso):
    """Students registered on or before the date who have no Present record that day."""
    db = get_db()
    rows = db.execute(
        """SELECT s.student_id, s.name, s.roll_number, s.email, s.parent_phone
           FROM students s
           WHERE date(s.created_at, 'localtime') <= ?
             AND NOT EXISTS (SELECT 1 FROM attendance a
                             WHERE a.student_id = s.student_id AND a.date = ?
                               AND a.status = 'Present')
           ORDER BY s.roll_number""",
        (date_iso, date_iso),
    ).fetchall()
    db.close()
    return rows


def recent_log(limit=30):
    db = get_db()
    rows = db.execute(
        """SELECT l.created_at, l.channel, l.recipient, l.mode, l.message, s.name
           FROM notification_log l LEFT JOIN students s ON s.student_id = l.student_id
           ORDER BY l.log_id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    db.close()
    return rows


def _log(db, student_id, channel, recipient, message, mode, notify_date):
    db.execute(
        """INSERT INTO notification_log
           (student_id, channel, recipient, message, mode, notify_date)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (student_id, channel, recipient, message, mode, notify_date),
    )
    db.commit()


def _already_logged(db, student_id, channel, notify_date, mode):
    row = db.execute(
        """SELECT 1 FROM notification_log
           WHERE student_id = ? AND channel = ? AND notify_date = ? AND mode = ? LIMIT 1""",
        (student_id, channel, notify_date, mode),
    ).fetchone()
    return row is not None


# ---------- Main job: notify the absentees of one date ----------
def notify_absentees(date_iso, channels):
    absentees = get_absentees(date_iso)
    pretty = datetime.strptime(date_iso, "%Y-%m-%d").strftime("%d %b %Y")

    summary = {c: {"sent": 0, "simulated": 0, "failed": 0, "skipped": 0, "not_tried": 0} for c in channels}
    broken = set()              # a live channel that failed once is not retried for everyone
    first_error = None

    db = get_db()
    try:
        for s in absentees:
            for channel in channels:
                live = email_live() if channel == "email" else sms_live()
                mode = "sent" if live else "simulated"

                if channel in broken:
                    summary[channel]["not_tried"] += 1
                    continue
                if _already_logged(db, s["student_id"], channel, date_iso, mode):
                    summary[channel]["skipped"] += 1
                    continue

                if channel == "email":
                    recipient = s["email"]
                    subject = "SmartAttend: absence on %s" % pretty
                    text = ("Dear %s,\n\nOur attendance records show that you were marked "
                            "absent on %s.\n\nIf this is a mistake, please contact your teacher.\n\n"
                            "SmartAttend" % (s["name"], pretty))
                else:
                    recipient = "+91" + s["parent_phone"]
                    text = ("SmartAttend: %s (%s) was absent on %s. "
                            "Please contact the college if this is a mistake."
                            % (s["name"], s["roll_number"], pretty))

                result = mode
                error = ""
                if live:
                    try:
                        if channel == "email":
                            _send_email(recipient, subject, text)
                        else:
                            _send_sms(recipient, text)
                    except Exception as e:
                        result = "failed"
                        error = _short_error(e)
                        if not isinstance(e, RuntimeError):     # a refused number is not a broken channel
                            broken.add(channel)
                        if first_error is None:
                            first_error = error

                logged_text = text if not error else text + "\n[error: %s]" % error
                _log(db, s["student_id"], channel, recipient, logged_text, result, date_iso)
                summary[channel][result] += 1
    finally:
        db.close()

    return {"absent_count": len(absentees), "summary": summary, "error": first_error}


# ---------- Test email ----------
def send_test_email(to):
    """Returns ('sent' | 'simulated' | 'failed', error_text)."""
    subject = "SmartAttend test email"
    body = "This is a test message from SmartAttend. Your email settings work."
    db = get_db()
    try:
        if email_live():
            try:
                _send_email(to, subject, body)
                _log(db, None, "email", to, body, "sent", None)
                return "sent", ""
            except Exception as e:
                error = _short_error(e)
                _log(db, None, "email", to, body + "\n[error: %s]" % error, "failed", None)
                return "failed", error
        _log(db, None, "email", to, body, "simulated", None)
        return "simulated", ""
    finally:
        db.close()
        