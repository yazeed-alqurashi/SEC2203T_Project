"""
School Data Management & Protection System - Flask prototype
Security features: bcrypt passwords, account lockout, per-role DB accounts (least privilege),
parameterized queries (SQL-injection safe), CSRF tokens, masked national IDs, audit log.
"""
import os, re, sys, math, secrets, datetime as dt
from functools import wraps
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config, national_id
import bcrypt, pymysql
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, g

app = Flask(__name__)
app.secret_key = config.require("SECRET_KEY", 32)   # signs the session cookie
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(minutes=30))

config.require("DATA_KEY", 16)                      # used by national_id.py
MAX_FAILS, LOCK_MIN = 5, 15
IP_MAX_FAILS = 30                                     # failures from one address in LOCK_MIN minutes
ATTENDANCE = ("present", "absent", "late", "excused")
PAGE_SIZE = 100
STATUSES = ("active", "graduated", "withdrawn")

# Each application role connects with its own limited MySQL account.
DB_ACCOUNTS = {
    role: (f"school_{role}", config.require(f"PW_{role.upper()}", 12))
    for role in ("auth", "admin", "teacher", "registrar", "guardian")
}


def connect(account):
    user, pw = DB_ACCOUNTS[account]
    return pymysql.connect(user=user, password=pw, database="school_db", charset="utf8mb4",
                           cursorclass=pymysql.cursors.DictCursor, autocommit=True, **config.server())


def db():
    """Connection for the current user's role (cached per request)."""
    if "db" not in g:
        g.db = connect(session.get("role", "auth"))
        if session.get("user_id"):
            with g.db.cursor() as c:
                c.execute("SET @app_user_id = %s", (session["user_id"],))
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn:
        conn.close()


# ---------------- security helpers ----------------
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent, expected = request.form.get("csrf", ""), session.get("csrf", "")
        # bytes comparison also accepts non-English input without crashing
        if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
            abort(400, "CSRF token invalid")


@app.after_request
def headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'"
    if request.endpoint != "static":
        resp.headers["Cache-Control"] = "no-store"       # personal data is not cached by the browser
    return resp


@app.before_request
def refresh_user():
    """Re-read the logged-in user from the database on every request, so that a
    disabled or deleted account loses access at once and role changes apply."""
    if "user_id" not in session or request.endpoint == "static":
        return
    conn = connect("auth")
    try:
        with conn.cursor() as c:
            c.execute("SELECT r.role_name, u.full_name, u.session_version, t.teacher_id, gu.guardian_id FROM users u "
                      "JOIN roles r ON r.role_id=u.role_id "
                      "LEFT JOIN teachers t ON t.user_id=u.user_id "
                      "LEFT JOIN guardians gu ON gu.user_id=u.user_id "
                      "WHERE u.user_id=%s AND u.is_active=1", (session["user_id"],))
            u = c.fetchone()
    finally:
        conn.close()
    if not u or u["session_version"] != session.get("sv"):
        session.clear()
        return
    session.update(role=u["role_name"], name=u["full_name"],
                   teacher_id=u["teacher_id"], guardian_id=u["guardian_id"])


def login_required(*roles):
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if roles and session["role"] not in roles:
                abort(403)
            return f(*a, **kw)
        return wrapper
    return deco


# ---------------- data isolation ----------------
def student_scope():
    """SQL condition on v_students_public limiting rows to what this user may see."""
    role = session["role"]
    if role in ("admin", "registrar"):
        return "1=1", []
    if role == "teacher":
        return ("class_id IN (SELECT class_id FROM teaching_assignments WHERE teacher_id=%s)",
                [session["teacher_id"]])
    if role == "guardian":
        return "guardian_id=%s", [session["guardian_id"]]
    return "1=0", []                                   # unknown role: nothing


# ---------------- list helpers ----------------
def contains(text):
    """LIKE pattern for 'contains text'; % and _ typed by the user are matched literally."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def fetch_page(cursor, sql, args, order):
    """One page of results. Fetches one extra row to know whether a next page exists."""
    page = min(max(request.args.get("page", 1, type=int), 1), 100000)
    cursor.execute(f"{sql} ORDER BY {order} LIMIT %s OFFSET %s",
                   args + [PAGE_SIZE + 1, (page - 1) * PAGE_SIZE])
    rows = cursor.fetchall()
    return rows[:PAGE_SIZE], {"page": page, "has_next": len(rows) > PAGE_SIZE}


# ---------------- authentication ----------------
# Compared against when the username does not exist, so both cases take similar time.
DUMMY_HASH = bcrypt.hashpw(secrets.token_bytes(16), bcrypt.gensalt(rounds=10))
# One message for every failure, so it does not reveal whether a username exists.
LOGIN_ERROR = "اسم المستخدم أو كلمة المرور غير صحيحة، أو الحساب مقفل مؤقتاً."


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").encode()
        too_long = len(password) > 72                  # bcrypt limit
        conn = connect("auth")
        try:
            with conn.cursor() as c:
                c.execute("SELECT COUNT(*) n FROM login_log WHERE ip_address=%s AND success=0 "
                          "AND attempted_at > NOW() - INTERVAL %s MINUTE", (request.remote_addr, LOCK_MIN))
                if c.fetchone()["n"] >= IP_MAX_FAILS:       # slows guessing across many accounts
                    flash(LOGIN_ERROR, "error")
                    return render_template("login.html")
                u = None
                if len(username) <= 50:
                    c.execute("SELECT u.*, r.role_name FROM users u JOIN roles r ON r.role_id=u.role_id "
                              "WHERE u.username=%s AND u.is_active=1", (username,))
                    u = c.fetchone()
                matches = bcrypt.checkpw(b"" if too_long else password,
                                         u["password_hash"].encode() if u else DUMMY_HASH)
                locked = bool(u and u["locked_until"] and u["locked_until"] > dt.datetime.now())
                ok = bool(u) and matches and not too_long and not locked
                c.execute("INSERT INTO login_log(username,success,ip_address) VALUES(%s,%s,%s)",
                          (username[:50], ok, request.remote_addr))
                if ok:
                    c.execute("UPDATE users SET failed_attempts=0, locked_until=NULL WHERE user_id=%s",
                              (u["user_id"],))
                    session.clear()
                    session.permanent = True
                    session.update(user_id=u["user_id"], role=u["role_name"], name=u["full_name"],
                                   username=username, sv=u["session_version"])
                    return redirect(url_for("dashboard"))
                if u and not locked:
                    # One statement, so parallel attempts are all counted.
                    # locked_until is set first because it reads the old failed_attempts.
                    c.execute("UPDATE users SET "
                              "locked_until = IF(failed_attempts+1 >= %s, %s, NULL), "
                              "failed_attempts = IF(failed_attempts+1 >= %s, 0, failed_attempts+1) "
                              "WHERE user_id=%s",
                              (MAX_FAILS, dt.datetime.now() + dt.timedelta(minutes=LOCK_MIN),
                               MAX_FAILS, u["user_id"]))
        finally:
            conn.close()
        flash(LOGIN_ERROR, "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    if "user_id" in session:                            # a copied cookie stops working too
        conn = connect("auth")
        try:
            with conn.cursor() as c:
                c.execute("UPDATE users SET session_version=session_version+1 WHERE user_id=%s",
                          (session["user_id"],))
        finally:
            conn.close()
    session.clear()
    return redirect(url_for("login"))


# ---------------- dashboard ----------------
@app.route("/")
@login_required()
def dashboard():
    c = db().cursor()
    stats = {}
    role = session["role"]
    if role in ("admin", "registrar", "teacher"):
        scope, args = student_scope()                  # teachers: own classes only
        c.execute(f"SELECT COUNT(*) n FROM v_students_public WHERE status='active' AND {scope}", args)
        stats["students"] = c.fetchone()["n"]
        c.execute("SELECT ROUND(100*SUM(present_days+late_days)/NULLIF(SUM(present_days+absent_days+late_days),0),1) p "
                  f"FROM v_attendance_summary WHERE student_id IN (SELECT student_id FROM v_students_public WHERE {scope})",
                  args)
        stats["attendance"] = c.fetchone()["p"]
    if role == "admin":
        c.execute("SELECT COUNT(*) n FROM audit_log WHERE changed_at > NOW() - INTERVAL 7 DAY")
        stats["audit7"] = c.fetchone()["n"]
        c.execute("SELECT COUNT(*) n FROM login_log WHERE success=0 AND attempted_at > NOW() - INTERVAL 1 DAY")
        stats["failed24"] = c.fetchone()["n"]
    return render_template("dashboard.html", stats=stats)


# ---------------- students (Add / Update / Delete / Search) ----------------
@app.route("/students")
@login_required("admin", "registrar", "teacher", "guardian")
def students():
    q = request.args.get("q", "").strip()
    c = db().cursor()
    scope, args = student_scope()
    sql = f"SELECT * FROM v_students_public WHERE {scope}"
    if q:
        sql += " AND (full_name LIKE %s OR class_name LIKE %s)"
        args += [contains(q), contains(q)]
    rows, pager = fetch_page(c, sql, args, "student_id DESC")     # newest first
    return render_template("students.html", rows=rows, q=q, pager=pager)


def _form_lists():
    c = db().cursor()
    c.execute("SELECT class_id, class_name FROM classes ORDER BY grade_level, class_name")
    classes = c.fetchall()
    c.execute("SELECT guardian_id, full_name FROM guardians ORDER BY full_name")
    return classes, c.fetchall()


def student_input(f, new):
    """Server-side validation. Returns (values, None) or (None, error message)."""
    name = f.get("full_name", "").strip()
    if not 1 <= len(name) <= 100:
        return None, "الاسم مطلوب (100 حرف كحد أقصى)."
    try:
        birth = dt.date.fromisoformat(f.get("birth_date", ""))
    except ValueError:
        return None, "تاريخ الميلاد غير صحيح."
    if not dt.date(1990, 1, 1) <= birth <= dt.date.today():
        return None, "تاريخ الميلاد غير صحيح."
    gender = f.get("gender")
    class_id, guardian_id = f.get("class_id", ""), f.get("guardian_id", "")
    if gender not in ("M", "F") or not all(x.isascii() and x.isdigit() for x in (class_id, guardian_id)):
        return None, "اختر الجنس والفصل وولي الأمر."
    values = [name, birth, gender]
    if new:
        nid = f.get("national_id", "").strip()
        if not (len(nid) == 10 and nid.isascii() and nid.isdigit()):
            return None, "رقم الهوية يجب أن يتكون من 10 أرقام."
        return values + [national_id.encrypt(nid), class_id, guardian_id], None
    status = f.get("status")
    if status not in STATUSES:
        return None, "الحالة غير صحيحة."
    return values + [class_id, guardian_id, status], None


def save_record(sql, values, missing="تعذّر الحفظ: سجل مرتبط غير موجود."):
    """Runs an insert or update. Database details go to the server log, not to the user."""
    try:
        with db().cursor() as c:
            c.execute(sql, values)
        return True
    except pymysql.IntegrityError:
        flash(missing, "error")
    except pymysql.MySQLError:
        app.logger.exception("Saving a record failed")
        flash("تعذّر الحفظ. تحقق من البيانات وحاول مرة أخرى.", "error")
    return False


@app.route("/students/new", methods=["GET", "POST"])
@login_required("admin", "registrar")
def student_new():
    if request.method == "POST":
        values, error = student_input(request.form, new=True)
        if error:
            flash(error, "error")
        elif save_record("INSERT INTO students(full_name,birth_date,gender,national_id_enc,class_id,guardian_id) "
                          "VALUES(%s,%s,%s,%s,%s,%s)", values,
                         "الفصل أو ولي الأمر المحدد غير موجود."):
            flash("تمت إضافة الطالب.", "ok")
            return redirect(url_for("students"))
    classes, guardians = _form_lists()
    return render_template("student_form.html", s=None, classes=classes, guardians=guardians)


@app.route("/students/<int:sid>/edit", methods=["GET", "POST"])
@login_required("admin", "registrar")
def student_edit(sid):
    c = db().cursor()
    c.execute("SELECT student_id,full_name,birth_date,gender,class_id,guardian_id,status,national_id_enc "
              "FROM students WHERE student_id=%s", (sid,))
    s = c.fetchone() or abort(404)
    s["masked_id"] = national_id.masked(s.pop("national_id_enc"))
    if request.method == "POST":
        values, error = student_input(request.form, new=False)
        if error:
            flash(error, "error")
        elif save_record("UPDATE students SET full_name=%s,birth_date=%s,gender=%s,class_id=%s,guardian_id=%s,status=%s "
                         "WHERE student_id=%s", values + [sid], "الفصل أو ولي الأمر المحدد غير موجود."):
            flash("تم تحديث بيانات الطالب.", "ok")
            return redirect(url_for("students"))
    classes, guardians = _form_lists()
    return render_template("student_form.html", s=s, classes=classes, guardians=guardians)


@app.route("/students/<int:sid>/delete", methods=["POST"])
@login_required("admin")
def student_delete(sid):
    try:
        with db().cursor() as c:
            deleted = c.execute("DELETE FROM students WHERE student_id=%s", (sid,))
    except pymysql.IntegrityError:                     # foreign key: grades or attendance exist
        flash("لا يمكن حذف طالب لديه درجات أو سجلات حضور. غيّر حالته إلى withdrawn بدلاً من ذلك.", "error")
        return redirect(url_for("students"))
    if not deleted:
        abort(404)
    flash("تم حذف الطالب (وسُجّلت العملية في سجل التدقيق).", "ok")
    return redirect(url_for("students"))


# ---------------- grades ----------------
@app.route("/grades")
@login_required("admin", "teacher", "guardian")
def grades():
    role, c = session["role"], db().cursor()
    sql = "SELECT * FROM v_grades_report WHERE 1=1"
    args = []
    if role == "guardian":
        sql += " AND student_id IN (SELECT student_id FROM v_students_public WHERE guardian_id=%s)"
        args.append(session["guardian_id"])
    if role == "teacher":
        sql += (" AND EXISTS (SELECT 1 FROM teaching_assignments t WHERE t.teacher_id=%s "
                "AND t.class_id=v_grades_report.class_id AND t.subject_id=v_grades_report.subject_id)")
        args.append(session["teacher_id"])
    q = request.args.get("q", "").strip()
    if q:
        sql += " AND full_name LIKE %s"; args.append(contains(q))
    rows, pager = fetch_page(c, sql, args, "full_name, subject_name, grade_id")
    return render_template("grades.html", rows=rows, q=q, pager=pager)


@app.route("/grades/<int:gid>/edit", methods=["POST"])
@login_required("teacher")
def grade_edit(gid):
    c = db().cursor()
    # Ownership check: the teacher must teach this class+subject
    c.execute("SELECT g.* FROM v_grades_report g JOIN teaching_assignments t "
              "ON t.class_id=g.class_id AND t.subject_id=g.subject_id "
              "WHERE g.grade_id=%s AND t.teacher_id=%s", (gid, session["teacher_id"]))
    row = c.fetchone()
    if not row:
        abort(403)
    save_grade(c, row["student_id"], row["subject_id"], row["term"])
    return redirect(url_for("grades"))


def save_grade(c, student_id, subject_id, term):
    """Validates the score from the form and saves it through sp_set_grade."""
    try:
        score = float(request.form.get("score", ""))
    except ValueError:
        score = math.nan
    if not (math.isfinite(score) and score >= 0):
        flash("أدخل درجة صحيحة (رقم لا يقل عن صفر).", "error")
        return
    try:
        c.callproc("sp_set_grade", (student_id, subject_id, term, score, session["user_id"]))
        flash("تم حفظ الدرجة.", "ok")
    except pymysql.MySQLError as e:
        reason = str(e.args[-1])
        if "finalized" in reason:
            flash("الدرجة معتمدة ولا يمكن تعديلها.", "error")
        elif "maximum" in reason:
            flash("الدرجة أعلى من الحد الأقصى للمادة.", "error")
        else:
            app.logger.exception("Saving a grade failed")
            flash("تعذّر حفظ الدرجة.", "error")


@app.route("/grades/new", methods=["GET", "POST"])
@login_required("teacher")
def grade_new():
    c = db().cursor()
    c.execute("SELECT a.assignment_id, a.class_id, a.subject_id, cl.class_name, s.subject_name "
              "FROM teaching_assignments a JOIN classes cl ON cl.class_id=a.class_id "
              "JOIN subjects s ON s.subject_id=a.subject_id WHERE a.teacher_id=%s "
              "ORDER BY cl.class_name, s.subject_name", (session["teacher_id"],))
    assignments = c.fetchall()
    source = request.form if request.method == "POST" else request.args
    chosen_id = source.get("assignment_id", type=int)
    term = source.get("term", 1, type=int)
    chosen, students = None, []
    if chosen_id is not None:
        chosen = next((a for a in assignments if a["assignment_id"] == chosen_id), None) or abort(403)
        if term not in (1, 2):
            abort(400)
        c.execute("SELECT student_id, full_name FROM v_students_public WHERE class_id=%s AND status='active' "
                  "AND student_id NOT IN (SELECT student_id FROM v_grades_report WHERE subject_id=%s AND term=%s) "
                  "ORDER BY full_name", (chosen["class_id"], chosen["subject_id"], term))
        students = c.fetchall()
    if request.method == "POST":
        sid = request.form.get("student_id", type=int)
        if not chosen or sid not in [s["student_id"] for s in students]:
            flash("لا يمكن إضافة درجة لهذا الطالب (ربما أُضيفت مسبقاً).", "error")
        else:
            save_grade(c, sid, chosen["subject_id"], term)
        return redirect(url_for("grade_new", assignment_id=chosen_id, term=term))
    return render_template("grade_form.html", assignments=assignments, chosen=chosen, term=term, students=students)


@app.route("/grades/finalize", methods=["GET", "POST"])
@login_required("admin")
def grade_finalize():
    c = db().cursor()
    if request.method == "POST":
        class_id, term = request.form.get("class_id", type=int), request.form.get("term", type=int)
        if class_id is None or term not in (1, 2):
            abort(400)
        c.callproc("sp_finalize_term", (class_id, term))
        flash("تم اعتماد الدرجات.", "ok")
        return redirect(url_for("grade_finalize"))
    c.execute("SELECT v.class_id, cl.class_name, v.term, COUNT(*) total, SUM(v.is_final) final_count "
              "FROM v_grades_report v JOIN classes cl ON cl.class_id=v.class_id "
              "GROUP BY v.class_id, cl.class_name, v.term ORDER BY cl.class_name, v.term")
    return render_template("finalize.html", rows=c.fetchall())


# ---------------- attendance ----------------
@app.route("/attendance")
@login_required("admin", "registrar", "teacher", "guardian")
def attendance():
    c = db().cursor()
    scope, args = student_scope()
    sql = ("SELECT * FROM v_attendance_summary WHERE student_id IN "
           f"(SELECT student_id FROM v_students_public WHERE {scope})")
    q = request.args.get("q", "").strip()
    if q:
        sql += " AND full_name LIKE %s"; args.append(contains(q))
    rows, pager = fetch_page(c, sql, args, "absent_days DESC, student_id")
    return render_template("attendance.html", rows=rows, q=q, pager=pager)


@app.route("/attendance/record", methods=["GET", "POST"])
@login_required("admin", "registrar", "teacher")
def attendance_record():
    c = db().cursor()
    if session["role"] == "teacher":
        c.execute("SELECT DISTINCT cl.class_id, cl.class_name FROM classes cl JOIN teaching_assignments a "
                  "ON a.class_id=cl.class_id WHERE a.teacher_id=%s ORDER BY cl.class_name", (session["teacher_id"],))
    else:
        c.execute("SELECT class_id, class_name FROM classes ORDER BY class_name")
    classes = c.fetchall()
    source = request.form if request.method == "POST" else request.args
    class_id = source.get("class_id", type=int)
    try:
        day = dt.date.fromisoformat(source.get("date") or dt.date.today().isoformat())
    except ValueError:
        abort(400)
    if day > dt.date.today() or day < dt.date(2000, 1, 1):
        flash("اختر تاريخاً صحيحاً ليس في المستقبل.", "error")
        day = dt.date.today()
        if request.method == "POST":
            return redirect(url_for("attendance_record", class_id=class_id))
    students = []
    if class_id is not None:
        if class_id not in [x["class_id"] for x in classes]:
            abort(403)
        c.execute("SELECT s.student_id, s.full_name, a.status, a.note FROM v_students_public s "
                  "LEFT JOIN v_attendance_daily a ON a.student_id=s.student_id AND a.att_date=%s "
                  "WHERE s.class_id=%s AND s.status='active' ORDER BY s.full_name", (day, class_id))
        students = c.fetchall()
    if request.method == "POST":
        saved = 0
        conn = db()
        conn.begin()                                    # all rows are saved, or none
        try:
            for s in students:                          # only students of the chosen class
                status = request.form.get(f"status_{s['student_id']}")
                if status in ATTENDANCE:
                    note = request.form.get(f"note_{s['student_id']}", "").strip()[:200] or None
                    c.callproc("sp_set_attendance", (s["student_id"], day, status, note, session["user_id"]))
                    saved += 1
            conn.commit()
            flash(f"تم حفظ الحضور ({saved} طالب).", "ok")
        except pymysql.MySQLError:
            conn.rollback()
            app.logger.exception("Saving attendance failed")
            flash("تعذّر حفظ الحضور.", "error")
        return redirect(url_for("attendance_record", class_id=class_id, date=day.isoformat()))
    return render_template("attendance_record.html", classes=classes, class_id=class_id, day=day,
                           today=dt.date.today(), students=students, statuses=ATTENDANCE)


# ---------------- guardians ----------------
@app.route("/guardians")
@login_required("admin", "registrar")
def guardians():
    c = db().cursor()
    q = request.args.get("q", "").strip()
    sql, args = ("SELECT g.guardian_id, g.full_name, g.phone, g.email, "
                 "(SELECT COUNT(*) FROM students s WHERE s.guardian_id=g.guardian_id) children "
                 "FROM guardians g WHERE 1=1"), []
    if q:
        sql += " AND (g.full_name LIKE %s OR g.phone LIKE %s)"
        args += [contains(q), contains(q)]
    rows, pager = fetch_page(c, sql, args, "g.guardian_id DESC")
    return render_template("guardians.html", rows=rows, q=q, pager=pager)


def guardian_input(f, new):
    name, phone = f.get("full_name", "").strip(), f.get("phone", "").strip()
    email = f.get("email", "").strip()
    if not 1 <= len(name) <= 100:
        return None, "الاسم مطلوب (100 حرف كحد أقصى)."
    if not re.fullmatch(r"\+?[0-9]{7,15}", phone):
        return None, "رقم الهاتف غير صحيح."
    if email and (len(email) > 100 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)):
        return None, "البريد الإلكتروني غير صحيح."
    values = [name, phone, email or None]
    if new:
        nid = f.get("national_id", "").strip()
        if not (len(nid) == 10 and nid.isascii() and nid.isdigit()):
            return None, "رقم الهوية يجب أن يتكون من 10 أرقام."
        values.append(national_id.encrypt(nid))
    return values, None


@app.route("/guardians/new", methods=["GET", "POST"])
@login_required("admin", "registrar")
def guardian_new():
    if request.method == "POST":
        values, error = guardian_input(request.form, new=True)
        if error:
            flash(error, "error")
        elif save_record("INSERT INTO guardians(full_name,phone,email,national_id_enc) VALUES(%s,%s,%s,%s)", values):
            flash("تمت إضافة ولي الأمر.", "ok")
            return redirect(url_for("guardians"))
    return render_template("guardian_form.html", g_=None)


@app.route("/guardians/<int:gid>/edit", methods=["GET", "POST"])
@login_required("admin", "registrar")
def guardian_edit(gid):
    c = db().cursor()
    c.execute("SELECT guardian_id,full_name,phone,email,national_id_enc FROM guardians WHERE guardian_id=%s", (gid,))
    row = c.fetchone() or abort(404)
    row["masked_id"] = national_id.masked(row.pop("national_id_enc"))
    if request.method == "POST":
        values, error = guardian_input(request.form, new=False)
        if error:
            flash(error, "error")
        elif save_record("UPDATE guardians SET full_name=%s,phone=%s,email=%s WHERE guardian_id=%s", values + [gid]):
            flash("تم تحديث بيانات ولي الأمر.", "ok")
            return redirect(url_for("guardians"))
    return render_template("guardian_form.html", g_=row)


@app.route("/guardians/<int:gid>/delete", methods=["POST"])
@login_required("admin")
def guardian_delete(gid):
    c = db().cursor()
    c.execute("SELECT user_id FROM guardians WHERE guardian_id=%s", (gid,))
    row = c.fetchone() or abort(404)
    conn = db()
    conn.begin()
    try:
        c.execute("DELETE FROM guardians WHERE guardian_id=%s", (gid,))
        if row["user_id"]:                              # the login account is disabled with it
            c.execute("UPDATE users SET is_active=0, session_version=session_version+1 WHERE user_id=%s",
                      (row["user_id"],))
        conn.commit()
        flash("تم حذف ولي الأمر.", "ok")
    except pymysql.IntegrityError:
        conn.rollback()
        flash("لا يمكن حذف ولي أمر مرتبط بطلاب.", "error")
    return redirect(url_for("guardians"))


# ---------------- user management (admin) ----------------
def password_problem(password):
    if len(password) < 8 or len(password.encode()) > 72:
        return "كلمة المرور من 8 أحرف على الأقل ولا تتجاوز 72 بايت."
    return None


def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10)).decode()


@app.route("/users")
@login_required("admin")
def users():
    c = db().cursor()
    q = request.args.get("q", "").strip()
    sql, args = ("SELECT u.user_id, u.username, u.full_name, u.is_active, u.locked_until > NOW() locked, r.role_name "
                 "FROM users u JOIN roles r ON r.role_id=u.role_id WHERE 1=1"), []
    if q:
        sql += " AND (u.username LIKE %s OR u.full_name LIKE %s)"
        args += [contains(q), contains(q)]
    rows, pager = fetch_page(c, sql, args, "u.user_id DESC")
    return render_template("users.html", rows=rows, q=q, pager=pager)


def create_user(c, f):
    """Creates the account and links it to a teacher or guardian record. Returns an error or None."""
    username, name = f.get("username", "").strip(), f.get("full_name", "").strip()
    password, role = f.get("password", ""), f.get("role", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,50}", username):
        return "اسم المستخدم من 3 إلى 50 حرفاً إنجليزياً أو رقماً."
    if not 1 <= len(name) <= 100:
        return "الاسم مطلوب (100 حرف كحد أقصى)."
    if password_problem(password):
        return password_problem(password)
    c.execute("SELECT role_id FROM roles WHERE role_name=%s", (role,))
    found = c.fetchone()
    if not found:
        return "اختر الدور."
    teacher, guardian = f.get("teacher_id", ""), f.get("guardian_id", type=int)
    if role == "guardian" and guardian is None:
        return "اختر سجل ولي الأمر (أضفه أولاً من صفحة أولياء الأمور)."
    conn = db()
    conn.begin()
    try:
        c.execute("INSERT INTO users(username,password_hash,role_id,full_name) VALUES(%s,%s,%s,%s)",
                  (username, hash_password(password), found["role_id"], name))
        uid = c.lastrowid
        linked = 1
        if role == "teacher" and teacher.isdigit():
            linked = c.execute("UPDATE teachers SET user_id=%s WHERE teacher_id=%s AND user_id IS NULL", (uid, teacher))
        elif role == "teacher":
            c.execute("INSERT INTO teachers(user_id,full_name,hire_date) VALUES(%s,%s,CURRENT_DATE)", (uid, name))
        elif role == "guardian":
            linked = c.execute("UPDATE guardians SET user_id=%s WHERE guardian_id=%s AND user_id IS NULL", (uid, guardian))
        if not linked:
            conn.rollback()
            return "السجل المحدد غير متاح."
        conn.commit()
    except pymysql.IntegrityError:
        conn.rollback()
        return "اسم المستخدم مستخدم مسبقاً."
    return None


@app.route("/users/new", methods=["GET", "POST"])
@login_required("admin")
def user_new():
    c = db().cursor()
    if request.method == "POST":
        error = create_user(c, request.form)
        if not error:
            flash("تم إنشاء المستخدم.", "ok")
            return redirect(url_for("users"))
        flash(error, "error")
    c.execute("SELECT teacher_id, full_name FROM teachers WHERE user_id IS NULL ORDER BY full_name")
    free_teachers = c.fetchall()
    c.execute("SELECT guardian_id, full_name FROM guardians WHERE user_id IS NULL ORDER BY full_name")
    return render_template("user_form.html", u=None, teachers=free_teachers, guardians=c.fetchall())


@app.route("/users/<int:uid>/edit", methods=["GET", "POST"])
@login_required("admin")
def user_edit(uid):
    c = db().cursor()
    c.execute("SELECT u.user_id, u.username, u.full_name, u.is_active, u.locked_until > NOW() locked, r.role_name "
              "FROM users u JOIN roles r ON r.role_id=u.role_id WHERE u.user_id=%s", (uid,))
    u = c.fetchone() or abort(404)
    if request.method == "POST":
        name, password = request.form.get("full_name", "").strip(), request.form.get("password", "")
        active = 1 if request.form.get("is_active") else 0
        myself = uid == session["user_id"]
        if not 1 <= len(name) <= 100:
            flash("الاسم مطلوب (100 حرف كحد أقصى).", "error")
        elif password and password_problem(password):
            flash(password_problem(password), "error")
        elif myself and not active:
            flash("لا يمكنك تعطيل حسابك.", "error")
        else:
            sql, args = "UPDATE users SET full_name=%s, is_active=%s", [name, active]
            if password:
                sql += ", password_hash=%s"
                args.append(hash_password(password))
            if password or not active:                   # end the user's open sessions
                sql += ", session_version=session_version+1"
            if request.form.get("unlock"):
                sql += ", failed_attempts=0, locked_until=NULL"
            c.execute(sql + " WHERE user_id=%s", args + [uid])
            if myself and password:                      # stay logged in after changing own password
                session["sv"] += 1
            flash("تم تحديث المستخدم.", "ok")
            return redirect(url_for("users"))
    return render_template("user_form.html", u=u)


# ---------------- admin: audit + login logs ----------------
@app.route("/audit")
@login_required("admin")
def audit():
    c = db().cursor()
    c.execute("SELECT a.*, u.username FROM audit_log a LEFT JOIN users u ON u.user_id=a.app_user_id "
              "ORDER BY a.log_id DESC LIMIT 100")
    audit_rows = c.fetchall()
    c.execute("SELECT * FROM login_log ORDER BY login_id DESC LIMIT 50")
    return render_template("audit.html", audit=audit_rows, logins=c.fetchall())


@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, msg="ليست لديك صلاحية للوصول إلى هذه الصفحة."), 403


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, msg="الصفحة أو السجل غير موجود."), 404


@app.errorhandler(400)
def bad(e):
    return render_template("error.html", code=400, msg=str(e.description)), 400


if __name__ == "__main__":
    app.run(debug=False, port=5000)
