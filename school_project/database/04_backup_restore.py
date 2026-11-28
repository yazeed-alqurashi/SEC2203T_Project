"""
Phase 5.3 - Backup and recovery (MySQL / MariaDB). Works on Windows, macOS and Linux.
    python 04_backup_restore.py backup
    python 04_backup_restore.py restore <file.sql.gz>     (replaces school_db)
    python 04_backup_restore.py demo                      (drops the attendance table, then restores it)
restore and demo ask for confirmation; add --yes to skip the question.
Settings come from school_project/.env. If the database tools are not on PATH,
set DB_BIN to their folder (for XAMPP on Windows: C:\\xampp\\mysql\\bin).
"""
import contextlib, datetime as dt, gzip, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import config
import pymysql

DB = "school_db"
BACKUP_DIR = os.environ.get("BACKUP_DIR") or os.path.join(HERE, "backups")
# A backup that lacks any of these is incomplete and is rejected.
REQUIRED = ([("TABLE", n) for n in ("students", "grades", "attendance", "users", "audit_log")]
            + [("PROCEDURE", n) for n in ("sp_set_grade", "sp_finalize_term", "sp_set_attendance")]
            + [("TRIGGER", "trg_grades_lock"), ("VIEW", "v_grades_report"), ("VIEW", "v_attendance_daily")])


def tool(*names):
    folder = os.environ.get("DB_BIN") or None
    for name in names:
        found = shutil.which(name, path=folder)
        if found:
            return found
    sys.exit(f"Could not find {' or '.join(names)}. Install the database client tools or set DB_BIN.")


@contextlib.contextmanager
def login_file(user, password):
    """A temporary option file, so the password never appears on the command line."""
    escaped = password.replace("\\", "\\\\").replace('"', '\\"')
    handle, path = tempfile.mkstemp(suffix=".cnf")      # readable by the current user only on macOS/Linux
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            f.write(f'[client]\nuser="{user}"\npassword="{escaped}"\n')
        yield path
    finally:
        os.remove(path)


def client_args(option_file):
    server = config.server()
    where = ([f"--socket={server['unix_socket']}"] if "unix_socket" in server else
             [f"--host={server['host']}", f"--port={server['port']}", "--protocol=TCP"])
    return [f"--defaults-extra-file={option_file}", *where, "--default-character-set=utf8mb4"]


def problem_with(path):
    """Returns why a backup file is unusable, or None if it looks complete."""
    try:
        with gzip.open(path, "rb") as f:
            text = f.read().decode("utf-8", errors="replace")
    except (OSError, EOFError) as e:
        return f"cannot read the file ({e})"
    if "-- Dump completed" not in text[-300:]:
        return "the dump is not complete"
    # names may or may not be quoted with backticks, depending on the object and tool
    missing = [name for kind, name in REQUIRED if not re.search(rf"\b{kind}\s+`?{name}\b", text)]
    return f"missing from the dump: {', '.join(missing)}" if missing else None


def backup(user=None, password=None, label="", best_effort=False):
    """best_effort saves what can still be read from a damaged database, marked "partial"."""
    user = user or "school_backup"
    password = password if password is not None else config.require("BK_PASS", 12)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    path = os.path.join(BACKUP_DIR, f"{DB}_{dt.datetime.now():%Y%m%d_%H%M%S_%f}{label}.sql.gz")
    part = path + ".part"
    try:
        with login_file(user, password) as option_file, gzip.open(part, "wb") as out, \
                tempfile.TemporaryFile() as errors:
            command = [tool("mariadb-dump", "mysqldump"), *client_args(option_file),
                       "--single-transaction", "--routines", "--triggers", "--events",
                       "--hex-blob", "--no-tablespaces", *(["--force"] if best_effort else []), DB]
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)
            shutil.copyfileobj(process.stdout, out)
            failed = process.wait() != 0
            errors.seek(0)
            messages = errors.read().decode(errors="replace")
        if failed and not best_effort:
            sys.exit("Backup failed:\n" + messages)
        problem = problem_with(part)
        if problem and not best_effort:
            sys.exit(f"Backup rejected: {problem}")
        if failed or problem:
            path = path.replace(".sql.gz", "_partial.sql.gz")
            print("Warning: the current database is damaged; only part of it could be saved.")
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)
    if os.name == "posix":
        os.chmod(path, 0o600)
    print(f"Backup created: {path}")
    return path


def sql(statement, database=None):
    conn = pymysql.connect(**config.server(), **config.root_login(), database=database,
                           charset="utf8mb4", autocommit=True)
    try:
        with conn.cursor() as c:
            c.execute(statement)
            return c.fetchall()
    finally:
        conn.close()


def routine_grants():
    """Dropping a procedure also removes the right to run it, so these are re-applied."""
    with open(os.path.join(HERE, "02_security.sql"), encoding="utf-8") as f:
        return re.findall(r"^(GRANT EXECUTE ON PROCEDURE [^;]+);", f.read(), re.MULTILINE)


def restore(path):
    problem = problem_with(path)                   # check BEFORE touching the database
    if problem:
        sys.exit(f"Nothing was changed. Cannot restore {path}: {problem}")
    root = config.root_login()
    if sql(f"SHOW DATABASES LIKE '{DB}'"):         # also proves the root login works
        backup(root["user"], root["password"], label="_before_restore", best_effort=True)
    sql(f"DROP DATABASE IF EXISTS {DB}")
    sql(f"CREATE DATABASE {DB} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    with login_file(root["user"], root["password"]) as option_file, gzip.open(path, "rb") as source:
        command = [tool("mariadb", "mysql"), *client_args(option_file), DB]
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        _, errors = process.communicate(source.read())
    if process.returncode != 0:
        sys.exit(f"Restore failed; {DB} may be incomplete. Use the *_before_restore backup.\n"
                 + errors.decode(errors="replace"))
    for grant in routine_grants():
        sql(grant)
    print(f"Restored from: {path}")


def summary():
    """Row counts and object counts, to compare before and after."""
    result = {t: sql(f"SELECT COUNT(*) FROM {t}", DB)[0][0] for (t, kind) in sql("SHOW FULL TABLES", DB)
              if kind == "BASE TABLE"}
    for label, source, column in [("views", "views", "table_schema"), ("triggers", "triggers", "trigger_schema"),
                                  ("procedures", "routines", "routine_schema")]:
        result[label] = sql(f"SELECT COUNT(*) FROM information_schema.{source} WHERE {column}='{DB}'")[0][0]
    return result


def confirm(question):
    if "--yes" not in sys.argv and input(f"{question} Type yes to continue: ").strip().lower() != "yes":
        sys.exit("Cancelled. Nothing further was changed.")


def demo():
    confirm(f"The demo DROPS the attendance table in {DB} and restores it from a new backup.")
    before = summary()
    print("[1] before:", before)
    path = backup()
    print("[2] simulating a disaster: DROP TABLE attendance")
    sql("DROP TABLE attendance", DB)
    print("[3] restoring...")
    restore(path)
    after = summary()
    print("[4] after: ", after)
    if after != before:
        sys.exit("Recovery check FAILED: counts differ.")
    print("Recovery check passed: all row and object counts match.")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--yes"]
    if args == ["backup"]:
        backup()
    elif len(args) == 2 and args[0] == "restore":
        confirm(f"This replaces ALL data in {DB} with the backup.")
        restore(args[1])
    elif args == ["demo"]:
        demo()
    else:
        sys.exit("usage: python 04_backup_restore.py backup | restore <file> | demo  [--yes]")
