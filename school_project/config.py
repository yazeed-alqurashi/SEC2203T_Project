"""
Shared settings. Secrets are read from environment variables or from the
untracked file school_project/.env (create it with: python setup_env.py).
Real environment variables take priority over the file.
"""
import os, sys

ENV_FILE = os.environ.get("ENV_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))


def load_env():
    if not os.path.exists(ENV_FILE):
        return
    with open(ENV_FILE, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip())


def require(name, min_length=1):
    """Return a setting, or stop with a clear message. There are no default secrets."""
    value = os.environ.get(name, "")
    if len(value) < min_length:
        sys.exit(f"Setting {name} is missing or shorter than {min_length} characters. "
                 f"Run 'python setup_env.py' in school_project/ or set it in {ENV_FILE}.")
    return value


def server():
    """Where the database server is (host and port, or a Unix socket)."""
    if os.environ.get("DB_SOCKET"):
        return {"unix_socket": os.environ["DB_SOCKET"]}
    return {"host": os.environ.get("DB_HOST") or "127.0.0.1", "port": int(os.environ.get("DB_PORT") or 3306)}


def root_login():
    """Database administrator login, used only by setup, seed, restore and tests."""
    return {"user": os.environ.get("DB_ROOT_USER") or "root",
            "password": os.environ.get("DB_ROOT_PASSWORD", "")}


load_env()
