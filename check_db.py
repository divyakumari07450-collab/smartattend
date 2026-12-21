# ===== Shows what is inside the database (passwords are NOT shown) =====
from database import get_db

db = get_db()

print("\nTables:")
for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
    print("  -", row["name"])

print("\nUsers:")
for row in db.execute("SELECT user_id, username, role FROM users"):
    print("  ", row["user_id"], row["username"], row["role"])

print("\nStudents:", db.execute("SELECT COUNT(*) FROM students").fetchone()[0])
print("Teachers:", db.execute("SELECT COUNT(*) FROM teachers").fetchone()[0])
print("Attendance records:", db.execute("SELECT COUNT(*) FROM attendance").fetchone()[0])
db.close()