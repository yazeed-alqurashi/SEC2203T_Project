# نظام إدارة بيانات المدرسة وحمايتها
SEC2203T – Databases Administration & Security (MySQL / MariaDB + Python Flask)

## التشغيل (على جهازك)
1. ثبّت MariaDB أو MySQL 8 (أو XAMPP) وPython 3.10+
2. من مجلد `school_project/`:
   ```
   python -m venv .venv
   .venv\Scripts\Activate.ps1          # على macOS:  source .venv/bin/activate
   pip install -r requirements.txt
   ```
   python setup_env.py
   ```
   ينشئ `setup_env.py` ملف `.env` بمفاتيح وكلمات مرور عشوائية خاصة بجهازك (القالب: `.env.example`).
   **لا ترفع `.env` إلى Git ولا تشاركه**؛ لكل جهاز ملفه وقاعدته.
   كلمة مرور `root` تُضبط في متغير بيئة: PowerShell: `$env:DB_ROOT_PASSWORD = "..."` — macOS: `export DB_ROOT_PASSWORD='...'`
3. من مجلد `database/` بالترتيب (**تحذير: الخطوة `01` تحذف قاعدة `school_db` إن وُجدت**):

   Windows PowerShell:
   ```
   python 00_accounts.py
   cmd /c "mysql --default-character-set=utf8mb4 -u root -p < 01_schema.sql"
   cmd /c "mysql --default-character-set=utf8mb4 -u root -p < 02_security.sql"
   python 03_seed.py
   ```
   macOS:
   ```
   python 00_accounts.py
   mysql --default-character-set=utf8mb4 -u root -p < 01_schema.sql
   mysql --default-character-set=utf8mb4 -u root -p < 02_security.sql
   python 03_seed.py
   ```
4. شغّل التطبيق: انتقل إلى مجلد `app` ثم `python app.py` وافتح http://127.0.0.1:5000

## Windows مع MariaDB المحمولة (بدون صلاحيات مدير)
فك ضغط `mariadb-11.4.14-winx64.zip` من mariadb.org إلى مجلد مثل `C:\Dev\mariadb-11.4`، ثم أنشئ القاعدة بـ `bin\mariadb-install-db.exe --datadir=...\data --password=...`.
على جهاز الطالب الأول: التشغيل `C:\Dev\mariadb-11.4\start-db.cmd` والإيقاف `stop-db.cmd`، و`DB_ROOT_PASSWORD` محفوظة كمتغير مستخدم في Windows، وأضف `DB_BIN` إلى `.env`.

## macOS (لم يُختبر بعد)
```
brew install python mariadb@11.4
brew services start mariadb@11.4
export PATH="$(brew --prefix mariadb@11.4)/bin:$PATH"
sudo "$(brew --prefix mariadb@11.4)/bin/mariadb" -e "ALTER USER 'root'@'localhost' IDENTIFIED BY 'CHOOSE_A_PASSWORD';"
export DB_ROOT_PASSWORD='CHOOSE_A_PASSWORD'
```
ثم من مجلد `school_project/`: استخدم `python3 -m venv .venv` ثم `source .venv/bin/activate` وتابع الخطوات أعلاه.
- في Homebrew يعمل `root` افتراضياً عبر `sudo` فقط، لذلك يلزم ضبط كلمة مرور له.
- إذا رُفض اتصال التطبيق بالقاعدة جرّب: `export DB_SOCKET=/tmp/mysql.sock`

## حسابات الدخول التجريبية
| الدور | المستخدم | كلمة المرور (في ملف `.env`) |
|---|---|---|
| مدير | admin1 | `DEMO_ADMIN_PASSWORD` |
| موظف تسجيل | registrar1 | `DEMO_REGISTRAR_PASSWORD` |
| معلم | teacher1 … teacher12 | `DEMO_TEACHER_PASSWORD` |
| ولي أمر | guardian1 … guardian90 | `DEMO_GUARDIAN_PASSWORD` |

يمكن للمدير إنشاء مستخدمين آخرين من صفحة المستخدمين.
يمكنك تغيير هذه القيم في `.env` **قبل** تشغيل `03_seed.py` (من 8 أحرف إلى 72 بايت).
كل البيانات **مصطنعة** (Faker). كلمات المرور محفوظة بـ bcrypt، والهوية الوطنية مشفّرة AES.

## الجداول (12)
roles, users, classes, subjects, teachers, guardians, students, teaching_assignments,
grades, attendance, audit_log, login_log (+ 3 Views).

## ما يغطيه المشروع من الشروط
| المتطلب | أين |
|---|---|
| إضافة/تعديل/حذف/بحث | الطلاب، أولياء الأمور، المستخدمون (تعطيل بدل الحذف)، الدرجات |
| الحضور واعتماد الدرجات | `/attendance/record` و `/grades/finalize` |
| مستخدمون وأدوار وصلاحيات | `00_accounts.py` و `02_security.sql` (حساب قاعدة بيانات لكل دور) + `app.py` |
| حماية البيانات والخصوصية | AES-256-GCM للهوية (المفتاح لا يُرسل للقاعدة)، Views، إخفاء الهوية (1XXXXXX890)، CSRF، CSP |
| نسخ احتياطي واستعادة | `04_backup_restore.py` |
| تشفير كلمات المرور | bcrypt مع salt (`03_seed.py` و `app.py`) |
| سجل تدقيق | Triggers → `audit_log` + صفحة `/audit` |
| قفل الحساب | 5 محاولات فاشلة → قفل 15 دقيقة؛ و30 محاولة من العنوان نفسه توقف الدخول 15 دقيقة |
| إنهاء الجلسات | تسجيل الخروج أو تغيير كلمة المرور يُبطل كل الجلسات السابقة |
| منع تعديل درجة معتمدة | Triggers `trg_grades_lock` (لا يعدّلها إلا مدير قاعدة البيانات root) |
| منع حذف طالب له سجلات | مفاتيح أجنبية `ON DELETE RESTRICT` |

## النسخ الاحتياطي والاستعادة
من مجلد `database/`:
```
python 04_backup_restore.py backup
python 04_backup_restore.py restore backups/<اسم الملف>.sql.gz
python 04_backup_restore.py demo
```
- إن لم تكن أدوات `mysqldump` و `mysql` في `PATH` فاضبط `DB_BIN` في `.env` (في XAMPP: `C:\xampp\mysql\bin`).
- الاستعادة تستبدل كل بيانات `school_db` وتطلب كتابة `yes`، وتحفظ نسخة من الوضع الحالي أولاً.
- ملفات النسخ غير مشفّرة وتحتوي بيانات حساسة: لا تشاركها. لا تحتوي على مفتاح `DATA_KEY`؛ تحتاج المفتاح نفسه لقراءة أرقام الهوية.
- على خادم جديد: نفّذ خطوات التشغيل أولاً (لإنشاء الحسابات والصلاحيات) ثم `restore`.

## الاختبارات
من مجلد `school_project/`: `python tests/test_security.py` (بعد إنشاء القاعدة وتعبئتها).
يختبر: تسجيل الدخول، SQL Injection، الصلاحيات، عزل بيانات المعلم وولي الأمر، CSRF، الإضافة والتعديل والحذف والبحث، حماية الدرجة المعتمدة، صلاحيات قاعدة البيانات، قفل الحساب.

## سيناريوهات العرض (Demo)
1. دخول admin1 ← لوحة المعلومات ← سجل التدقيق.
2. دخول teacher1 ← تعديل درجة ← ظهورها في سجل التدقيق عند admin مع حساب قاعدة البيانات.
3. teacher1 يفتح `/audit` ← 403.
4. guardian1 ← يرى أبناءه فقط.
5. إدخال `' OR 1=1 --` في البحث ← لا نتائج.
6. 5 محاولات دخول خاطئة ← قفل الحساب (الرسالة نفسها لكل فشل).
7. registrar1 يضيف طالباً ← admin1 يحذفه (مع رسالة تأكيد). حذف طالب له درجات ← مرفوض.
8. `python 04_backup_restore.py demo` ← حذف جدول ثم استعادته ومقارنة الأعداد.
9. في قاعدة البيانات: `mysql -u school_teacher -p school_db` (كلمة المرور `PW_TEACHER`) ثم `UPDATE grades SET is_final=0;` ← مرفوض.
10. admin1 ← الدرجات ← اعتماد الدرجات لفصل ← يحاول المعلم تعديلها ← لا يمكن.
11. teacher1 ← الحضور ← تسجيل الحضور، ثم إضافة درجة للفصل الدراسي الثاني.
12. admin1 ← المستخدمون ← إنشاء مستخدم، تعطيله، أو إعادة تعيين كلمة مروره.
