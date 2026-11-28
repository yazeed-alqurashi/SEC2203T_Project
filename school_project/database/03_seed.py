"""
Generates SYNTHETIC demo data for school_db (no real people).
Run after 00_accounts.py, 01_schema.sql and 02_security.sql:
    python 03_seed.py
Settings come from school_project/.env (see setup_env.py).
"""
import os, sys, random, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config, national_id
import bcrypt, pymysql
from faker import Faker

fake = Faker("ar_SA")
Faker.seed(2026); random.seed(2026)


def demo_password(setting):
    pw = config.require(setting, 8)
    if len(pw.encode()) > 72:                 # bcrypt uses at most 72 bytes
        sys.exit(f"{setting} must be at most 72 bytes.")
    return pw

PASSWORDS = {role: demo_password(f"DEMO_{role.upper()}_PASSWORD")
             for role in ("admin", "registrar", "teacher", "guardian")}
conn = pymysql.connect(**config.server(), **config.root_login(),
                       database="school_db", charset="utf8mb4", autocommit=False)
cur = conn.cursor()

def hp(pw): return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=10)).decode()
def nid(): return "1" + "".join(random.choices("0123456789", k=9))   # fake 10-digit id
def phone(): return "05" + "".join(random.choices("0123456789", k=8))

cur.execute("SELECT role_id, role_name FROM roles")
R = {n: i for i, n in cur.fetchall()}

# --- demo logins (passwords are demo values, stored as bcrypt) ---
demo = [("admin1", "admin", "مدير النظام"),
        ("registrar1", "registrar", "موظف التسجيل")]
for u, r, n in demo:
    cur.execute("INSERT INTO users(username,password_hash,role_id,full_name) VALUES(%s,%s,%s,%s)",
                (u, hp(PASSWORDS[r]), R[r], n))

# --- subjects ---
subjects = ["الرياضيات", "العلوم", "اللغة العربية", "اللغة الإنجليزية", "الدراسات الإسلامية",
            "الاجتماعيات", "الحاسب الآلي", "التربية البدنية"]
for s in subjects:
    cur.execute("INSERT INTO subjects(subject_name) VALUES(%s)", (s,))
cur.execute("SELECT subject_id FROM subjects"); sub_ids = [r[0] for r in cur.fetchall()]

# --- classes (grades 1-6, sections A/B) ---
for g in range(1, 7):
    for sec in "AB":
        cur.execute("INSERT INTO classes(class_name,grade_level,academic_year) VALUES(%s,%s,%s)",
                    (f"Grade {g} - {sec}", g, "2026-2027"))
cur.execute("SELECT class_id FROM classes"); class_ids = [r[0] for r in cur.fetchall()]

# --- teachers (with login accounts) ---
teacher_ids = []
for i in range(1, 13):
    name = fake.name()
    uname = f"teacher{i}"
    cur.execute("INSERT INTO users(username,password_hash,role_id,full_name) VALUES(%s,%s,%s,%s)",
                (uname, hp(PASSWORDS["teacher"]), R["teacher"], name))
    uid = cur.lastrowid
    cur.execute("INSERT INTO teachers(user_id,full_name,national_id_enc,phone,email,hire_date) "
                "VALUES(%s,%s,%s,%s,%s,%s)",
                (uid, name, national_id.encrypt(nid()), phone(), f"{uname}@demo-school.test",
                 fake.date_between("-12y", "-1y")))
    teacher_ids.append(cur.lastrowid)

# --- teaching assignments: each class gets every subject with a teacher ---
for c in class_ids:
    for s in sub_ids:
        cur.execute("INSERT INTO teaching_assignments(teacher_id,class_id,subject_id) VALUES(%s,%s,%s)",
                    (random.choice(teacher_ids), c, s))

# --- guardians + students ---
N_STUDENTS = 240
guardian_cache = []
for i in range(1, 91):
    name = fake.name_male()
    uname = f"guardian{i}"
    cur.execute("INSERT INTO users(username,password_hash,role_id,full_name) VALUES(%s,%s,%s,%s)",
                (uname, hp(PASSWORDS["guardian"]), R["guardian"], name))
    uid = cur.lastrowid
    cur.execute("INSERT INTO guardians(user_id,full_name,phone,national_id_enc,email) "
                "VALUES(%s,%s,%s,%s,%s)",
                (uid, name, phone(), national_id.encrypt(nid()), f"{uname}@demo-school.test"))
    guardian_cache.append(cur.lastrowid)

student_ids = []
for i in range(N_STUDENTS):
    c = random.choice(class_ids)
    cur.execute("SELECT grade_level FROM classes WHERE class_id=%s", (c,))
    g = cur.fetchone()[0]
    birth = dt.date(2026 - (g + 5), random.randint(1, 12), random.randint(1, 28))
    gender = random.choice("MF")
    name = fake.name_male() if gender == "M" else fake.name_female()
    cur.execute("INSERT INTO students(full_name,birth_date,gender,national_id_enc,class_id,guardian_id,enrolled_on) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s)",
                (name, birth, gender, national_id.encrypt(nid()), c, random.choice(guardian_cache), "2026-09-01"))
    student_ids.append((cur.lastrowid, c))

# --- grades (term 1) ---
for sid, _ in student_ids:
    for sub in sub_ids:
        cur.execute("INSERT INTO grades(student_id,subject_id,term,score) VALUES(%s,%s,1,%s)",
                    (sid, sub, random.randint(55, 100)))

# --- attendance (last 20 school days) ---
days, d = [], dt.date(2026, 11, 11)
while len(days) < 20:
    if d.weekday() not in (4, 5):          # skip Fri/Sat
        days.append(d)
    d -= dt.timedelta(days=1)
for sid, _ in student_ids:
    for d in days:
        st = random.choices(["present", "absent", "late", "excused"], [88, 6, 4, 2])[0]
        cur.execute("INSERT INTO attendance(student_id,att_date,status) VALUES(%s,%s,%s)", (sid, d, st))

conn.commit()
print("Seed complete.")
print("Users: admin1, registrar1, teacher1-12, guardian1-90. Passwords: the DEMO_*_PASSWORD settings in .env")
