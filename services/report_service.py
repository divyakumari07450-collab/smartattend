# ===== SmartAttend - Report service (numbers for the charts) =====
import re
from datetime import date, datetime

from database import get_db

LOW_LIMIT = 75
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _pct(part, whole):
    return round(part / whole * 100) if whole else 0


def _month_label(month, fmt="%B %Y"):
    return datetime.strptime(month + "-01", "%Y-%m-%d").strftime(fmt)


def _previous_months(month, count):
    """The given month and the (count - 1) months before it, oldest first."""
    year, mon = int(month[:4]), int(month[5:])
    months = []
    for _ in range(count):
        months.append("%04d-%02d" % (year, mon))
        mon -= 1
        if mon == 0:
            mon, year = 12, year - 1
    return list(reversed(months))


def build_report(month_arg):
    today = date.today()
    this_month = today.strftime("%Y-%m")
    month = month_arg if MONTH_RE.match(month_arg or "") else this_month
    if month > this_month:
        month = this_month

    db = get_db()
    students = db.execute(
        """SELECT student_id, name, roll_number, branch, semester,
                  date(created_at, 'localtime') AS joined
           FROM students ORDER BY roll_number"""
    ).fetchall()
    rows = db.execute(
        "SELECT student_id, date FROM attendance WHERE status = 'Present'"
    ).fetchall()
    db.close()

    present_on = {}      # date -> set of student ids present that day
    present_by = {}      # student id -> set of dates present
    for r in rows:
        present_on.setdefault(r["date"], set()).add(r["student_id"])
        present_by.setdefault(r["student_id"], set()).add(r["date"])

    class_days = sorted(present_on)
    joined = {s["student_id"]: s["joined"] for s in students}

    def eligible_on(day):
        """Students who count for that day (already registered, or present)."""
        return {sid for sid, j in joined.items() if j <= day} | present_on.get(day, set())

    # ----- every student -----
    student_rows = []
    total_attended = total_possible = 0
    for s in students:
        mine = present_by.get(s["student_id"], set())
        days = {d for d in class_days if d >= s["joined"]} | mine
        total, attended = len(days), len(mine)
        total_attended += attended
        total_possible += total
        student_rows.append({
            "name": s["name"], "roll_number": s["roll_number"],
            "branch": s["branch"], "semester": s["semester"],
            "attended": attended, "total": total,
            "percent": _pct(attended, total) if total else None,
        })

    with_data = [s for s in student_rows if s["percent"] is not None]
    at_risk = sum(1 for s in with_data if s["percent"] < LOW_LIMIT)

    # ----- today -----
    today_iso = today.isoformat()
    eligible_today = len(eligible_on(today_iso))
    present_today = len(present_on.get(today_iso, set()))

    # ----- daily (chosen month) -----
    daily = []
    for d in class_days:
        if d.startswith(month):
            eligible = len(eligible_on(d))
            present = len(present_on[d])
            daily.append({
                "label": datetime.strptime(d, "%Y-%m-%d").strftime("%d %b"),
                "present": present, "absent": eligible - present,
                "percent": _pct(present, eligible),
            })

    # ----- monthly (6 months ending at the chosen month) -----
    monthly = []
    for m in _previous_months(month, 6):
        present = eligible = classes = 0
        for d in class_days:
            if d.startswith(m):
                classes += 1
                present += len(present_on[d])
                eligible += len(eligible_on(d))
        monthly.append({
            "label": _month_label(m, "%b %Y"), "classes": classes,
            "percent": _pct(present, eligible) if eligible else None,
        })

    return {
        "month": month, "month_label": _month_label(month),
        "this_month": this_month, "low_limit": LOW_LIMIT,
        "total_students": len(students), "class_days": len(class_days),
        "overall_percent": _pct(total_attended, total_possible),
        "at_risk": at_risk, "ok_count": len(with_data) - at_risk,
        "today": {"present": present_today, "absent": eligible_today - present_today,
                  "eligible": eligible_today},
        "students": student_rows, "daily": daily, "monthly": monthly,
    }
