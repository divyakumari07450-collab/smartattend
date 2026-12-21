# ===== SmartAttend - Settings =====
# TEMPORARY settings for development.
# In Phase 5 the admin account moves into the database,
# and in Phase 12 secret values move into a .env file.

# Used by Flask to protect login sessions. Change this to any long random text.
SECRET_KEY = "change-this-to-a-long-random-text-123456"

# Temporary admin account. CHANGE the password to your own.
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin@123"
# ===== Phase 10: notification settings (read from the .env file) =====
import os

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_env_file():
    """Read KEY=VALUE lines from .env into the environment."""
    path = os.path.join(_BASE_DIR, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()

NOTIFY_MODE = os.environ.get("NOTIFY_MODE", "demo").strip().lower()    # demo or live
EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.gmail.com").strip()
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587") or 587)
EMAIL_USER = os.environ.get("EMAIL_USER", "").strip()
EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD", "").replace(" ", "")  # Google shows it with spaces
EMAIL_FROM_NAME = os.environ.get("EMAIL_FROM_NAME", "SmartAttend").strip()
TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_FROM = os.environ.get("TWILIO_FROM", "").strip()
