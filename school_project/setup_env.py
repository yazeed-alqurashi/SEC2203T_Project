"""
Creates school_project/.env with new random secrets for this computer.
    python setup_env.py
An existing file is never overwritten. The file is ignored by Git: do not share it.
"""
import os, secrets, sys
import config


def password():
    # random part plus upper, lower, digit and symbol, to satisfy MySQL password policies
    return secrets.token_urlsafe(12) + "aA1!"


if os.path.exists(config.ENV_FILE):
    sys.exit(f"{config.ENV_FILE} already exists. Nothing was changed.")

settings = [
    ("# Application secrets", None),
    ("SECRET_KEY", secrets.token_hex(32)),
    ("# Encrypts national IDs. Changing it after seeding makes stored IDs unreadable.", None),
    ("DATA_KEY", secrets.token_hex(32)),
    ("# Database server", None),
    ("DB_HOST", "127.0.0.1"),
    ("DB_PORT", "3306"),
    ("# Your own database administrator password (leave empty if root has none)", None),
    ("DB_ROOT_PASSWORD", ""),
    ("# Passwords for the limited database accounts", None),
    *[(name, password()) for name in
      ("PW_AUTH", "PW_ADMIN", "PW_TEACHER", "PW_REGISTRAR", "PW_GUARDIAN", "BK_PASS")],
    ("# Login passwords for the demo users of the web application (you may change them before seeding)", None),
    *[(name, password()) for name in
      ("DEMO_ADMIN_PASSWORD", "DEMO_REGISTRAR_PASSWORD", "DEMO_TEACHER_PASSWORD", "DEMO_GUARDIAN_PASSWORD")],
]

with open(config.ENV_FILE, "x", encoding="utf-8", newline="\n") as f:
    for name, value in settings:
        f.write(name + "\n" if value is None else f"{name}={value}\n")
if os.name == "posix":
    os.chmod(config.ENV_FILE, 0o600)
print(f"Created {config.ENV_FILE}")
print("Next: set DB_ROOT_PASSWORD in that file if your root account has a password.")
