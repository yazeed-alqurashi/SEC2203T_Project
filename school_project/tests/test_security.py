"""
Security and main-operation tests. Needs a database that was set up and seeded.
    python tests/test_security.py
Settings come from school_project/.env, including DB_ROOT_PASSWORD (used to prepare
and clean up test data) and the DEMO_*_PASSWORD values used when seeding.
Temporary students and grades are removed afterwards. Entries added to audit_log and
login_log remain. Do not run it while someone is using the application.
"""
import datetime as dt, os, random, re, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), os.path.join(HERE, "..", "app")]
import config, national_id, pymysql
import app as A

A.app.config["TESTING"] = True
ok = bad = 0


def new_client(ip=None):
    """Each run uses its own made-up address, so the per-address login limit does not carry over."""
    c = A.app.test_client()
    c.environ_base["REMOTE_ADDR"] = ip or RUN_IP
    return c


RUN_IP = "10.%d.%d.%d" % tuple(random.randint(1, 250) for _ in range(3))


def check(name, cond):
    global ok, bad
    print(("PASS " if cond else "FAIL ") + name)
    ok += bool(cond); bad += (not cond)


root = pymysql.connect(**config.server(), **config.root_login(), database="school_db",
                       charset="utf8mb4", autocommit=True)


def q(sql, args=None):
    with root.cursor() as c:
        c.execute(sql, args)
        return c.fetchall()


def csrf(c):
    c.get("/login"); c.get("/")
    with c.session_transaction() as s:
        return s["csrf"]


def client(user, password=None):
    role = user.rstrip("0123456789")
    if password is None:
        password = config.require(f"DEMO_{role.upper()}_PASSWORD")
    c = new_client()
    r = c.post("/login", data={"username": user, "password": password, "csrf": csrf(c)})
    return c, r


def post(c, url, **data):
    return c.post(url, data=dict(data, csrf=csrf(c)), follow_redirects=True)


def text(response):
    return response.get_data(as_text=True)


def db_error(account, sql, args=None):
    """Error message if the database account is refused, otherwise None (change rolled back)."""
    conn = A.connect(account); conn.autocommit(False)
    try:
        conn.cursor().execute(sql, args)
        return None
    except pymysql.MySQLError as e:
        return str(e.args[-1])
    finally:
        conn.rollback(); conn.close()


def run_tests(made):
    print("-- authentication")
    a, r = client("admin1"); check("admin login", r.status_code == 302)
    _, r = client("admin1", "wrong-password"); check("wrong password rejected", r.status_code == 200)
    _, r = client("admin1' OR '1'='1", "x"); check("SQL injection in login fails", r.status_code == 200)
    _, r = client("admin1", "a" * 200); check("very long password handled", r.status_code == 200)
    _, r = client("x" * 200, "x"); check("very long username handled", r.status_code == 200)
    check("POST without CSRF token refused", a.post("/logout", data={}).status_code == 400)
    check("CSRF token required for new visitors", new_client().post("/login", data={"csrf": "x"}).status_code == 400)
    check("password stored as bcrypt hash", q("SELECT password_hash FROM users WHERE username='admin1'")[0][0].startswith("$2"))

    print("-- role access")
    a, _ = client("admin1"); reg, _ = client("registrar1"); t, _ = client("teacher1"); g, _ = client("guardian1")
    for who, c in (("registrar", reg), ("teacher", t), ("guardian", g)):
        check(f"{who} blocked from audit log", c.get("/audit").status_code == 403)
        check(f"{who} cannot delete a student", post(c, "/students/1/delete").status_code == 403)
    check("guardian blocked from add student", g.get("/students/new").status_code == 403)
    check("teacher blocked from add student", t.get("/students/new").status_code == 403)
    check("registrar blocked from grades", reg.get("/grades").status_code == 403)

    print("-- data isolation")
    own = {x[0] for x in q("SELECT s.student_id FROM students s JOIN guardians g USING(guardian_id) "
                           "JOIN users u ON u.user_id=g.user_id WHERE u.username='guardian1'")}
    shown = {int(x) for x in re.findall(r"<tr><td>(\d+)</td>", text(g.get("/students")))}
    check("guardian sees exactly their own children", own and shown == own)
    teacher_uid, teacher_id = q("SELECT u.user_id, t.teacher_id FROM users u JOIN teachers t USING(user_id) WHERE u.username='teacher1'")[0]
    class_id, subject_id = q("SELECT class_id, subject_id FROM teaching_assignments WHERE teacher_id=%s LIMIT 1", (teacher_id,))[0]
    mine = {x[0] for x in q("SELECT s.student_id FROM students s WHERE s.class_id IN "
                            "(SELECT class_id FROM teaching_assignments WHERE teacher_id=%s)", (teacher_id,))}
    shown = {int(x) for x in re.findall(r"<tr><td>(\d+)</td>", text(t.get("/students")))}
    check("teacher sees only students of own classes", shown and shown <= mine)
    other = q("SELECT g.grade_id FROM grades g JOIN students s USING(student_id) WHERE NOT EXISTS "
              "(SELECT 1 FROM teaching_assignments a WHERE a.teacher_id=%s AND a.class_id=s.class_id "
              "AND a.subject_id=g.subject_id) LIMIT 1", (teacher_id,))[0][0]
    check("teacher cannot edit another class's grade", post(t, f"/grades/{other}/edit", score="50").status_code == 403)

    print("-- add, search, update, delete")
    guardian_id = q("SELECT MIN(guardian_id) FROM guardians")[0][0]
    name = "ZZ Test Student"
    form = dict(full_name=name, birth_date="2017-03-04", gender="M", national_id="1987654321",
                class_id=class_id, guardian_id=guardian_id)
    r = post(reg, "/students/new", **form)
    sid = q("SELECT MAX(student_id) FROM students WHERE full_name=%s", (name,))[0][0]
    check("add student", sid is not None)
    made.append(sid)
    check("new student visible on the first list page", f"<tr><td>{sid}</td>" in text(r))
    check("search finds the student", f"<tr><td>{sid}</td>" in text(a.get("/students", query_string={"q": name})))
    check("SQL injection in search returns nothing", "لا توجد نتائج" in text(a.get("/students", query_string={"q": "' OR 1=1 --"})))
    check("national ID stored encrypted", b"1987654321" not in q("SELECT national_id_enc FROM students WHERE student_id=%s", (sid,))[0][0])
    check("national ID shown masked", "1XXXXXX321" in text(reg.get(f"/students/{sid}/edit")))
    post(reg, f"/students/{sid}/edit", **dict(form, full_name=name + " 2", status="active"))
    check("update student", q("SELECT full_name FROM students WHERE student_id=%s", (sid,))[0][0] == name + " 2")
    post(reg, f"/students/{sid}/edit", **dict(form, full_name="", status="active"))
    check("invalid update refused", q("SELECT full_name FROM students WHERE student_id=%s", (sid,))[0][0] == name + " 2")

    print("-- grades")
    q("INSERT INTO grades(student_id,subject_id,term,score) VALUES(%s,%s,1,60)", (sid, subject_id))
    gid = q("SELECT grade_id FROM grades WHERE student_id=%s", (sid,))[0][0]
    score = lambda: float(q("SELECT score FROM grades WHERE grade_id=%s", (gid,))[0][0])
    post(t, f"/grades/{gid}/edit", score="77"); check("teacher edits own grade", score() == 77)
    log = q("SELECT db_user, app_user_id FROM audit_log WHERE table_name='grades' AND record_id=%s AND action='UPDATE' "
            "ORDER BY log_id DESC LIMIT 1", (gid,))[0]
    check("audit records database account and web user", log[0].startswith("school_teacher@") and log[1] == teacher_uid)
    for value in ("500", "-1", "abc"):
        post(t, f"/grades/{gid}/edit", score=value); check(f"score {value} refused", score() == 77)
    q("UPDATE grades SET is_final=1 WHERE grade_id=%s", (gid,))
    check("final grade has no edit box", f"/grades/{gid}/edit" not in text(t.get("/grades", query_string={"q": name})))
    post(t, f"/grades/{gid}/edit", score="10"); check("final grade cannot be changed in the app", score() == 77)
    msg = db_error("teacher", "CALL sp_set_grade(%s,%s,1,10,%s)", (sid, subject_id, teacher_uid))
    check("final grade cannot be changed through the procedure", msg and "finalized" in msg)

    print("-- delete rule")
    r = post(a, f"/students/{sid}/delete")
    check("student with grades cannot be deleted", "لا يمكن حذف" in text(r) and q("SELECT 1 FROM students WHERE student_id=%s", (sid,)))
    q("DELETE FROM grades WHERE student_id=%s", (sid,))
    post(a, f"/students/{sid}/delete")
    check("student without records can be deleted", not q("SELECT 1 FROM students WHERE student_id=%s", (sid,)))
    check("delete has a confirmation message", "data-confirm" in text(a.get("/students")) and a.get("/static/confirm.js").status_code == 200)

    print("-- database privileges (bypassing the application)")
    for account, sql in [("teacher", "UPDATE grades SET is_final=0"), ("teacher", "UPDATE grades SET score=1"),
                         ("teacher", "DELETE FROM students"), ("teacher", "SELECT national_id_enc FROM students"),
                         ("teacher", "INSERT INTO audit_log(table_name,record_id,action,db_user) VALUES('x',1,'UPDATE','x')"),
                         ("guardian", "SELECT * FROM guardians"), ("guardian", "UPDATE v_grades_report SET score=100"),
                         ("registrar", "SELECT * FROM grades"), ("admin", "DELETE FROM audit_log"),
                         ("admin", "UPDATE grades SET score=1"), ("admin", "DROP TRIGGER trg_grades_lock"),
                         ("auth", "UPDATE users SET role_id=1")]:
        msg = db_error(account, sql)
        check(f"{account} refused: {sql[:45]}", msg and "denied" in msg.lower())

    print("-- account lockout and sessions")
    for _ in range(5):
        client("teacher2", "bad-password")
    _, r = client("teacher2"); check("account locked after 5 failures", r.status_code == 200)
    q("UPDATE users SET locked_until=NULL, failed_attempts=0 WHERE username='teacher2'")
    t2, r = client("teacher2"); check("login works after unlock", r.status_code == 302)
    q("UPDATE users SET is_active=0 WHERE username='teacher2'")
    check("disabled user loses the open session", t2.get("/students").status_code == 302)



def run_feature_tests(made):
    a, _ = client("admin1"); reg, _ = client("registrar1"); t, _ = client("teacher1"); g, _ = client("guardian1")
    teacher_uid, teacher_id = q("SELECT u.user_id, t.teacher_id FROM users u JOIN teachers t USING(user_id) WHERE u.username='teacher1'")[0]
    assignment_id, class_id, subject_id = q("SELECT assignment_id, class_id, subject_id FROM teaching_assignments "
                                            "WHERE teacher_id=%s ORDER BY assignment_id LIMIT 1", (teacher_id,))[0]
    foreign_class = q("SELECT class_id FROM classes WHERE class_id NOT IN "
                      "(SELECT class_id FROM teaching_assignments WHERE teacher_id=%s) LIMIT 1", (teacher_id,))

    print("-- guardian management")
    gform = dict(full_name="ZZ Test Guardian", phone="0511111111", email="zz@demo-school.test", national_id="1555555999")
    post(reg, "/guardians/new", **gform)
    row = q("SELECT guardian_id, national_id_enc FROM guardians WHERE full_name=%s", ("ZZ Test Guardian",))
    check("registrar adds guardian", len(row) == 1)
    gid, stored = row[0]
    check("guardian national ID encrypted and decryptable by the app",
          b"1555555999" not in stored and national_id.decrypt(stored) == "1555555999")
    check("guardian ID shown masked", "1XXXXXX999" in text(reg.get(f"/guardians/{gid}/edit")))
    check("guardian search", "ZZ Test Guardian" in text(a.get("/guardians", query_string={"q": "0511111111"})))
    post(reg, f"/guardians/{gid}/edit", **dict(gform, phone="0522222222"))
    check("guardian update", q("SELECT phone FROM guardians WHERE guardian_id=%s", (gid,))[0][0] == "0522222222")
    for bad_value in (dict(full_name=""), dict(phone="abc"), dict(email="nope"), dict(national_id="12")):
        before = q("SELECT COUNT(*) FROM guardians")[0][0]
        post(reg, "/guardians/new", **dict(gform, **bad_value))
        check(f"invalid guardian refused: {list(bad_value)[0]}", q("SELECT COUNT(*) FROM guardians")[0][0] == before)
    for who, c in (("teacher", t), ("guardian", g)):
        check(f"{who} blocked from guardians", c.get("/guardians").status_code == 403)
    check("registrar cannot delete guardian", post(reg, f"/guardians/{gid}/delete").status_code == 403)
    busy = q("SELECT guardian_id FROM students LIMIT 1")[0][0]
    post(a, f"/guardians/{busy}/delete")
    check("guardian with students cannot be deleted", q("SELECT 1 FROM guardians WHERE guardian_id=%s", (busy,)))

    print("-- user management")
    pw1, pw2 = "Zz-test-password-1", "Zz-test-password-2"
    uform = dict(username="zz_guard", full_name="ZZ Guardian User", password=pw1, role="guardian", guardian_id=gid, teacher_id="")
    for who, c in (("registrar", reg), ("teacher", t), ("guardian", g)):
        check(f"{who} blocked from user management", c.get("/users").status_code == 403
              and post(c, "/users/new", **uform).status_code == 403)
    for label, bad_value in [("short password", dict(password="short")), ("long password", dict(password="x" * 80)),
                             ("bad username", dict(username="a b")), ("bad role", dict(role="root")),
                             ("guardian role without record", dict(guardian_id="")), ("duplicate username", dict(username="admin1"))]:
        before = q("SELECT COUNT(*) FROM users")[0][0]
        post(a, "/users/new", **dict(uform, **bad_value))
        check(f"user refused: {label}", q("SELECT COUNT(*) FROM users")[0][0] == before)
    post(a, "/users/new", **uform)
    uid = q("SELECT user_id FROM users WHERE username='zz_guard'")
    check("admin creates guardian user linked to record", uid and q("SELECT user_id FROM guardians WHERE guardian_id=%s", (gid,))[0][0] == uid[0][0])
    uid = uid[0][0]
    check("new password stored as bcrypt", q("SELECT password_hash FROM users WHERE user_id=%s", (uid,))[0][0].startswith("$2"))
    new, r = client("zz_guard", pw1); check("new user can log in", r.status_code == 302)
    post(a, f"/users/{uid}/edit", full_name="ZZ Renamed", password=pw2, is_active="1")
    check("password reset ends open session", new.get("/students").status_code == 302)
    check("old password refused, new accepted", client("zz_guard", pw1)[1].status_code == 200 and client("zz_guard", pw2)[1].status_code == 302)
    for _ in range(5):
        client("zz_guard", "bad-password")
    post(a, f"/users/{uid}/edit", full_name="ZZ Renamed", password="", is_active="1", unlock="1")
    new, r = client("zz_guard", pw2); check("admin unlocks account", r.status_code == 302)
    post(a, f"/users/{uid}/edit", full_name="ZZ Renamed", password="")
    check("deactivated user loses session and cannot log in", new.get("/students").status_code == 302 and client("zz_guard", pw2)[1].status_code == 200)
    me = q("SELECT user_id FROM users WHERE username='admin1'")[0][0]
    post(a, f"/users/{me}/edit", full_name="X", password="")
    check("admin cannot deactivate own account", q("SELECT is_active FROM users WHERE user_id=%s", (me,))[0][0] == 1)
    post(a, "/users/new", username="zz_teach", full_name="ZZ Teacher User", password=pw1, role="teacher", teacher_id="", guardian_id="")
    zt, r = client("zz_teach", pw1)
    check("new teacher user gets a teacher record and sees no students",
          r.status_code == 302 and "لا توجد نتائج" in text(zt.get("/students")))

    print("-- logout ends copied sessions")
    victim, _ = client("registrar1")
    victim.get("/students")
    cookie = victim.get_cookie("session").value
    post(victim, "/logout")
    thief = new_client(); thief.set_cookie("session", cookie)
    check("copied cookie refused after logout", thief.get("/students").status_code == 302)
    check("pages are not cached", a.get("/students").headers.get("Cache-Control") == "no-store")
    reg, _ = client("registrar1")

    print("-- adding grades")
    gu = q("SELECT MIN(guardian_id) FROM students")[0][0]
    post(reg, "/students/new", full_name="ZZ Feature Student", birth_date="2017-03-04", gender="F",
         national_id="1987654321", class_id=class_id, guardian_id=gu)
    sid = q("SELECT MAX(student_id) FROM students WHERE full_name='ZZ Feature Student'")[0][0]
    made.append(sid)
    page = f"/grades/new?assignment_id={assignment_id}&term=2"
    check("grade form lists student without grade", f'value="{sid}"' in text(t.get(page)))
    add = dict(assignment_id=assignment_id, term=2, student_id=sid)
    grade = lambda: q("SELECT score FROM grades WHERE student_id=%s AND subject_id=%s AND term=2", (sid, subject_id))
    for value in ("500", "-1", "abc"):
        post(t, "/grades/new", score=value, **add); check(f"new grade {value} refused", not grade())
    post(t, "/grades/new", score="81", **add)
    check("teacher adds term 2 grade", grade() and float(grade()[0][0]) == 81)
    post(t, "/grades/new", score="10", **add)
    check("second add does not overwrite", float(grade()[0][0]) == 81)
    other = q("SELECT assignment_id FROM teaching_assignments WHERE teacher_id<>%s LIMIT 1", (teacher_id,))[0][0]
    check("teacher cannot use another assignment", post(t, "/grades/new", assignment_id=other, term=2, student_id=sid, score="1").status_code == 403)
    for who, c in (("admin", a), ("registrar", reg), ("guardian", g)):
        check(f"{who} cannot add grades", c.get("/grades/new").status_code == 403)

    print("-- attendance")
    day = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    att = lambda: q("SELECT status, note FROM attendance WHERE student_id=%s AND att_date=%s", (sid, day))
    def record(c, status, cls=class_id, date=day, note=""):
        return post(c, "/attendance/record", class_id=cls, date=date, **{f"status_{sid}": status, f"note_{sid}": note})
    record(t, "late", note="bus"); check("teacher records attendance", att() == (("late", "bus"),))
    record(t, "present"); check("teacher corrects attendance", att()[0][0] == "present")
    record(reg, "excused"); check("registrar records attendance", att()[0][0] == "excused")
    record(a, "absent"); check("admin records attendance", att()[0][0] == "absent")
    record(t, "bogus"); check("invalid status ignored", att()[0][0] == "absent")
    future = (dt.date.today() + dt.timedelta(days=2)).isoformat()
    record(t, "late", date=future)
    check("future date refused", not q("SELECT 1 FROM attendance WHERE student_id=%s AND att_date=%s", (sid, future)))
    check("guardian cannot record attendance", g.get("/attendance/record").status_code == 403)
    if foreign_class:
        check("teacher blocked from another class", record(t, "late", cls=foreign_class[0][0]).status_code == 403)
        outsider = q("SELECT student_id FROM students WHERE class_id=%s LIMIT 1", (foreign_class[0][0],))[0][0]
        msg = db_error("teacher", "CALL sp_set_attendance(%s,%s,'late',NULL,%s)", (outsider, day, teacher_uid))
        check("procedure blocks teacher for another class", msg and "not assigned" in msg)
    log = q("SELECT db_user FROM audit_log WHERE table_name='attendance' ORDER BY log_id DESC LIMIT 1")
    check("attendance change audited with database account", log and log[0][0].startswith("school_admin@"))
    check("guardian change audited", q("SELECT 1 FROM audit_log WHERE table_name='guardians' AND record_id=%s AND action='UPDATE'", (gid,)))
    for account, sql in [("teacher", "UPDATE attendance SET status='present'"), ("registrar", "UPDATE attendance SET status='present'"),
                         ("admin", "DELETE FROM attendance"), ("guardian", "SELECT * FROM v_attendance_daily")]:
        msg = db_error(account, sql)
        check(f"{account} refused: {sql[:45]}", msg and "denied" in msg.lower())

    print("-- finalizing grades")
    for who, c in (("teacher", t), ("registrar", reg), ("guardian", g)):
        check(f"{who} cannot finalize", post(c, "/grades/finalize", class_id=class_id, term=2).status_code == 403)
    check("finalize page lists the class", f'name="class_id" value="{class_id}"' in text(a.get("/grades/finalize")))
    post(a, "/grades/finalize", class_id=class_id, term=2)
    check("admin finalizes class term", q("SELECT is_final FROM grades WHERE student_id=%s AND term=2", (sid,))[0][0] == 1)
    gid2 = q("SELECT grade_id FROM grades WHERE student_id=%s AND term=2", (sid,))[0][0]
    post(t, f"/grades/{gid2}/edit", score="5"); check("finalized grade unchanged", float(grade()[0][0]) == 81)

    print("-- login limit per address")
    for i in range(A.IP_MAX_FAILS):
        c = new_client("10.255.0." + str(RUN_IP.split(".")[3]))
        c.post("/login", data={"csrf": csrf(c), "username": f"nobody{i}", "password": "x"})
    blocked = "10.255.0." + str(RUN_IP.split(".")[3])
    c = new_client(blocked)
    r = c.post("/login", data={"csrf": csrf(c), "username": "admin1", "password": config.require("DEMO_ADMIN_PASSWORD")})
    check("address blocked after many failures", r.status_code == 200)
    check("other addresses unaffected", client("admin1")[1].status_code == 302)
    q("DELETE FROM login_log WHERE ip_address=%s", (blocked,))


def clean_up_features(made):
    for sid in made:
        if sid:
            q("DELETE FROM attendance WHERE student_id=%s", (sid,))
    for name in ("zz_guard", "zz_teach"):
        q("DELETE FROM teachers WHERE full_name='ZZ Teacher User'")
        q("DELETE FROM users WHERE username=%s", (name,))
    q("DELETE FROM guardians WHERE full_name='ZZ Test Guardian'")


made = []
try:
    run_tests(made)
    run_feature_tests(made)
finally:                                                    # clean up even if a test crashes
    clean_up_features(made)
    for sid in made:
        if sid:
            q("DELETE FROM grades WHERE student_id=%s", (sid,))
            q("DELETE FROM students WHERE student_id=%s", (sid,))
    q("UPDATE users SET is_active=1, locked_until=NULL, failed_attempts=0 WHERE username='teacher2'")
    root.close()
print(f"\n{ok} passed, {bad} failed")
sys.exit(1 if bad else 0)
