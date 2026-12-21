import getpass

from database import init_db, get_db
from werkzeug.security import generate_password_hash
from services import security_service

init_db()
security_service.ensure_schema()

password = getpass.getpass("New admin password: ")
problem = security_service.check_new_password(password, "admin")
if problem:
    raise SystemExit(problem)

db = get_db()
db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE role = 'admin'",
           (generate_password_hash(password),))
db.commit()
db.close()
print("Admin password set.")
