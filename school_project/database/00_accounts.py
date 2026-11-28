"""
Phase 5: creates the limited database accounts used by the application.
Run FIRST (before 01_schema.sql). Privileges are granted in 02_security.sql.
    python 00_accounts.py
Passwords come from school_project/.env, so none are stored in the source code.
Re-running removes these accounts and their privileges: run 02_security.sql again afterwards.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config
import pymysql

ACCOUNTS = {                     # account name -> setting that holds its password
    "school_auth": "PW_AUTH",
    "school_admin": "PW_ADMIN",
    "school_teacher": "PW_TEACHER",
    "school_registrar": "PW_REGISTRAR",
    "school_guardian": "PW_GUARDIAN",
    "school_backup": "BK_PASS",
}

passwords = {user: config.require(setting, 12) for user, setting in ACCOUNTS.items()}
conn = pymysql.connect(**config.server(), **config.root_login(), charset="utf8mb4", autocommit=True)
with conn.cursor() as cur:
    for user, pw in passwords.items():
        cur.execute(f"DROP USER IF EXISTS '{user}'@'localhost'")
        cur.execute(f"CREATE USER '{user}'@'localhost' IDENTIFIED BY %s", (pw,))
    # A backup must include stored procedures; without this right they are silently left out.
    cur.execute("SELECT VERSION()")
    if "mariadb" in cur.fetchone()[0].lower():
        cur.execute("GRANT SELECT ON mysql.proc TO 'school_backup'@'localhost'")
    else:                                               # MySQL 8.0.20 or newer
        cur.execute("GRANT SHOW_ROUTINE ON *.* TO 'school_backup'@'localhost'")
conn.close()
print(f"Created {len(passwords)} database accounts.")
