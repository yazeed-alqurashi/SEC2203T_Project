"""
Live demonstration of Phase 5 (security). Needs a seeded database.
    python tests/security_demo.py
School data is not changed: statements that might write are rolled back, and the
account used for the lockout demonstration is restored. Entries stay in login_log.
Backup and recovery (5.3) is demonstrated separately:
    python database/04_backup_restore.py demo
"""
import os, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), os.path.join(HERE, "..", "app")]
import bcrypt, pymysql
import config, national_id
import app as A

sys.stdout.reconfigure(encoding="utf-8")
root = pymysql.connect(**config.server(), **config.root_login(), database="school_db",
                       charset="utf8mb4", autocommit=True)


def q(sql, args=None):
    with root.cursor() as c:
        c.execute(sql, args)
        return c.fetchall()


def attempt(account, sql):
    """Runs a statement with a limited database account, then rolls it back."""
    conn = A.connect(account); conn.autocommit(False)
    try:
        conn.cursor().execute(sql)
        result = "ALLOWED"
    except pymysql.MySQLError as e:
        result = f"REFUSED: error {e.args[0]}: {e.args[1]}"
    finally:
        conn.rollback(); conn.close()
    print(f"[school_{account}] {sql}\n    -> {result}")


def title(text):
    print(f"\n=== {text} ===")


def web_login(password, ip="10.9.9.9"):
    c = A.app.test_client(); c.environ_base["REMOTE_ADDR"] = ip
    c.get("/login")
    with c.session_transaction() as s:
        token = s["csrf"]
    r = c.post("/login", data={"csrf": token, "username": "teacher12", "password": password})
    return "logged in" if r.status_code == 302 else "refused"


title("Server")
print("Database version:", q("SELECT VERSION()")[0][0])

title("5.1 Users and roles")
for role, n in q("SELECT r.role_name, COUNT(*) FROM users u JOIN roles r USING(role_id) GROUP BY r.role_name ORDER BY 1"):
    print(f"{role}: {n} users")

title("5.1 Privileges of the teacher database account")
for (grant,) in q("SHOW GRANTS FOR 'school_teacher'@'localhost'"):
    if "IDENTIFIED" not in grant:                    # the first line contains a password hash
        print(grant)

title("5.1 Allowed and refused database actions")
attempt("teacher", "SELECT COUNT(*) FROM v_students_public")
attempt("teacher", "UPDATE grades SET score = 100")
attempt("teacher", "DELETE FROM students")
attempt("registrar", "SELECT * FROM grades")
attempt("guardian", "SELECT * FROM guardians")
attempt("admin", "DELETE FROM audit_log")
attempt("admin", "DROP TABLE students")

title("5.1 Web access by role (HTTP status: 200 allowed, 403 forbidden)")
pages = ["/students", "/grades", "/guardians", "/users", "/audit"]
print("role       " + "".join(f"{p:>12}" for p in pages))
for user in ("admin1", "registrar1", "teacher1", "guardian1"):
    role = user[:-1]
    c = A.app.test_client()
    uid, sv = q("SELECT user_id, session_version FROM users WHERE username=%s", (user,))[0]
    with c.session_transaction() as s:               # session prepared directly for this table
        s.update(user_id=uid, sv=sv, role=role, name=user, username=user)
    print(f"{role:11}" + "".join(f"{c.get(p).status_code:>12}" for p in pages))

title("5.1 Account lockout (teacher12)")
password = config.require("DEMO_TEACHER_PASSWORD")
try:
    print("correct password:", web_login(password))
    for i in range(1, 6):
        print(f"wrong password, attempt {i}:", web_login("wrong-password"))
    attempts, until = q("SELECT failed_attempts, locked_until FROM users WHERE username='teacher12'")[0]
    print("locked until:", until)
    print("correct password while locked:", web_login(password))
finally:
    q("UPDATE users SET failed_attempts=0, locked_until=NULL WHERE username='teacher12'")
    print("account unlocked again")

title("5.2 National ID: stored, masked")
sid, stored = q("SELECT student_id, national_id_enc FROM students ORDER BY student_id LIMIT 1")[0]
print(f"student {sid} stored value ({len(stored)} bytes, AES-256-GCM): {stored.hex()[:48]}...")
print("shown in the application:", national_id.masked(stored))

title("5.2 View without the national ID")
print("v_students_public columns:", ", ".join(r[0] for r in q("SHOW COLUMNS FROM v_students_public")))

title("5.2 Grade protection and audit (rolled back)")
root.autocommit(False)
gid = q("SELECT MIN(grade_id) FROM grades")[0][0]
q("UPDATE grades SET is_final=1 WHERE grade_id=%s", (gid,))
for row in q("SELECT table_name, record_id, action, new_value, db_user FROM audit_log ORDER BY log_id DESC LIMIT 1"):
    print("audit entry:", " | ".join(str(x) for x in row))
root.rollback(); root.autocommit(True)
student, subject, teacher_user = q(
    "SELECT g.student_id, g.subject_id, t.user_id FROM grades g JOIN students s USING(student_id) "
    "JOIN teaching_assignments a ON a.class_id=s.class_id AND a.subject_id=g.subject_id "
    "JOIN teachers t USING(teacher_id) WHERE t.user_id IS NOT NULL LIMIT 1")[0]
other = q("SELECT user_id FROM teachers WHERE user_id IS NOT NULL AND teacher_id NOT IN "
          "(SELECT a.teacher_id FROM teaching_assignments a JOIN students s USING(class_id) "
          "WHERE s.student_id=%s AND a.subject_id=%s) LIMIT 1", (student, subject))[0][0]
attempt("teacher", f"CALL sp_set_grade({student},{subject},1,50,{other})")
attempt("teacher", "UPDATE grades SET is_final = 0")

title("5.2 A finalized grade cannot be changed by its own teacher")
gid, student, subject, term, score, teacher_user = q(
    "SELECT g.grade_id, g.student_id, g.subject_id, g.term, g.score, t.user_id FROM grades g "
    "JOIN students s USING(student_id) JOIN teaching_assignments a ON a.class_id=s.class_id AND a.subject_id=g.subject_id "
    "JOIN teachers t USING(teacher_id) WHERE t.user_id IS NOT NULL AND g.is_final=0 LIMIT 1")[0]
try:
    q("UPDATE grades SET is_final=1 WHERE grade_id=%s", (gid,))
    attempt("teacher", f"CALL sp_set_grade({student},{subject},{term},{0 if score else 1},{teacher_user})")
    print("score unchanged:", q("SELECT score FROM grades WHERE grade_id=%s", (gid,))[0][0] == score)
finally:
    q("UPDATE grades SET is_final=0 WHERE grade_id=%s", (gid,))
    print("grade returned to draft")

title("5.2 SQL injection text is treated as data")
c = A.app.test_client(); c.environ_base["REMOTE_ADDR"] = "10.9.9.10"; c.get("/login")
with c.session_transaction() as s:
    token = s["csrf"]
r = c.post("/login", data={"csrf": token, "username": "admin1' OR '1'='1", "password": "x"})
print("login with \"admin1' OR '1'='1\":", "logged in" if r.status_code == 302 else "refused")

title("5.4 Password hashing (bcrypt)")
rows = q("SELECT username, password_hash FROM users WHERE username IN ('teacher1','teacher2') ORDER BY username")
for name, h in rows:
    print(f"{name}: {h[:29]}... ({len(h)} characters)")
print("teacher1 and teacher2 share a demo password; stored hashes differ:", rows[0][1] != rows[1][1])
print("correct password verifies:", bcrypt.checkpw(password.encode(), rows[0][1].encode()))
print("wrong password verifies:", bcrypt.checkpw(b"wrong-password", rows[0][1].encode()))
root.close()
