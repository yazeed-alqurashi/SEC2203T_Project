# CLAUDE.md – School Data Management and Protection System

University project for **SEC2203T – Database Administration & Security**.
Two students work on it, on separate computers with separate Claude Code accounts.
Conversations are not shared, so project knowledge must live in this file and in `PROGRESS.md`.

## Instructions for Claude Code sessions

1. Read `PROGRESS.md` before doing anything. It holds the current state, known bugs and next tasks.
2. The primary source of truth is the instructor's `SEC2203T_Course_Project_Guidelines` PDF. It is **not in this public repository**: each student keeps a copy in the project root (ignored by Git). If it is missing, ask the student for it; the summary at the end of this file is only a summary. Do not invent requirements or skip any.
3. This is an existing project. Do not rebuild it, change the stack or the idea, or delete or overwrite files without a clear reason agreed with the student.
4. Keep code simple enough for both students to explain in the demo. No unnecessary features or libraries.
5. Never claim something works unless it was actually run. Never invent screenshots or test results.
6. Write documentation in clear, natural academic English, without exaggeration.
7. Explain important changes and findings in simple language.
8. After finishing work, update `PROGRESS.md` (status, bugs, what was tested, next tasks). Update this file if structure, schema or rules change.
9. Run `git pull` before starting. Commit or push only when the student asks. This repository is **public**: never commit `.env`, passwords, personal details, student IDs or the instructor's files.
10. `database/01_schema.sql` **drops and recreates** `school_db`. Ask before running it on a database that holds data worth keeping. Ask before other schema changes too.
11. Never write passwords or keys into source files or documents. Never weaken a security rule to make a test pass.

## Current state (2026-11-29)

Features complete; automated checks passed (120 feature and security, 22 backup, 34 browser; see `docs/04_test_results.md`). **Next step: manual check M01**; M01-M12, screenshots, report and presentation remain. Read the HANDOVER section of `PROGRESS.md` first.

## Overview

A web system for a primary school (grades 1–6) that manages students, guardians, teachers, classes, subjects, grades and attendance, and protects that data.

The objectives below are inferred from the code. The official problem statement and objectives (Phase 1) have not been written yet.

- Store school records in one relational database.
- Give each type of user access only to what their role needs.
- Protect sensitive data (passwords, national IDs).
- Record changes and login attempts, and support backup and recovery.

All sample data is synthetic (Faker, `ar_SA` locale). The user interface is in Arabic (right-to-left).

## Technologies

| Part | Technology |
|---|---|
| Database | MariaDB (tested: 11.4.14 on Windows) or MySQL 8 (not tested) |
| Backend | Python 3.10+, Flask |
| DB driver | PyMySQL, hand-written SQL (no ORM) |
| Password hashing | bcrypt |
| Sample data | Faker |
| Frontend | Jinja2 templates, one CSS file, one small script (`confirm.js`) |
| Backup | Python script calling `mariadb-dump`/`mysqldump` (`.sh` shortcut) |

Packages are listed in `school_project/requirements.txt` (minimum versions only).

## Layout

```
SEC2203T_Project/                 <- repository root, start Claude Code here
├── CLAUDE.md, PROGRESS.md, .gitignore, .gitattributes
├── SEC2203T_Course_Project_Guidelines*.pdf   (local copy only, never committed)
├── docs/                     (system analysis, database design, ER diagram)
└── school_project/
    ├── README.md                 (Arabic: setup, accounts, backup, tests, demo scenarios)
    ├── requirements.txt
    ├── config.py                 (reads .env; no default secrets)
    ├── national_id.py            (AES-256-GCM for national IDs)
    ├── .env.example
    ├── setup_env.py              (creates .env with random secrets)
    ├── app/app.py                (all routes and security helpers)
    ├── app/templates/            (HTML templates; base.html layout, _pager.html)
    ├── app/static/               (style.css, confirm.js)
    ├── database/00_accounts.py   (database accounts)
    ├── database/01_schema.sql    (12 tables, indexes)
    ├── database/02_security.sql  (roles, triggers, procedures, views, privileges)
    ├── database/03_seed.py       (synthetic data)
    ├── database/04_backup_restore.py / .sh
    └── tests/                    (test_security.py, security_demo.py)
```

## Architecture

Browser → Flask (`app.py`) → MariaDB/MySQL.

- Login and the per-request user check use the limited account `school_auth`.
- Each request re-reads the user's role and active state (`refresh_user`), then connects with the account of that role (`school_admin`, `school_teacher`, `school_registrar`, `school_guardian`). `db()` caches the connection and sets `@app_user_id` for the audit triggers.
- Access control: `@login_required(roles)` and `student_scope()` in the app, plus `GRANT`s in `02_security.sql`. **Which individual teacher or guardian may see which rows is enforced only in the application.**

Settings come from `school_project/.env` (untracked; template `.env.example`) or environment variables, which take priority. `ENV_FILE` can point to another file.
`SECRET_KEY`, `DATA_KEY`, `DB_HOST`, `DB_PORT`, `DB_SOCKET`, `DB_ROOT_USER`, `DB_ROOT_PASSWORD`, `PW_AUTH`, `PW_ADMIN`, `PW_TEACHER`, `PW_REGISTRAR`, `PW_GUARDIAN`, `BK_PASS`, `DEMO_ADMIN_PASSWORD`, `DEMO_REGISTRAR_PASSWORD`, `DEMO_TEACHER_PASSWORD`, `DEMO_GUARDIAN_PASSWORD`, `DB_BIN`, `BACKUP_DIR`.

`DATA_KEY` must stay the same for a seeded database and its backups.

## Database (`school_db`)

| Table | Key columns | Relationships |
|---|---|---|
| `roles` | PK `role_id`; `role_name` unique | |
| `users` | PK `user_id`; `username` unique; `password_hash`, `failed_attempts`, `locked_until`, `is_active`, `session_version` | FK `role_id` → roles (required) |
| `classes` | PK `class_id`; `grade_level` 1–12; unique (`class_name`, `academic_year`) | |
| `subjects` | PK `subject_id`; `subject_name` unique; `max_grade` | |
| `teachers` | PK `teacher_id`; `national_id_enc`, `email` unique, `hire_date` | FK `user_id` → users (optional, unique, SET NULL) |
| `guardians` | PK `guardian_id`; `phone`, `national_id_enc` | FK `user_id` → users (optional, unique, SET NULL) |
| `students` | PK `student_id`; `birth_date`, `gender`, `national_id_enc`, `status` | FK `class_id` → classes, `guardian_id` → guardians (both required) |
| `teaching_assignments` | PK `assignment_id`; unique (`teacher_id`, `class_id`, `subject_id`) | FKs to teachers, classes, subjects (CASCADE) |
| `grades` | PK `grade_id`; `term` 1 or 2, `score` ≥ 0, `is_final`; unique (`student_id`, `subject_id`, `term`) | FK `student_id` (RESTRICT), `subject_id`, `entered_by` → users (SET NULL) |
| `attendance` | PK `attendance_id`; `att_date`, `status`; unique (`student_id`, `att_date`) | FK `student_id` (RESTRICT) |
| `audit_log` | PK `log_id`; table, record, action, old/new value, `db_user`, `app_user_id` | no foreign keys |
| `login_log` | PK `login_id`; username, success, IP, time | no foreign keys |

Cardinality (for the ER diagram): one role has many users; a user is at most one teacher or guardian; one guardian has zero or more students and each student has exactly one guardian; one class has many students and each student is in exactly one class; teachers, classes and subjects are linked through `teaching_assignments`; a student has many grades and attendance records.

Other objects:

- **Views:** `v_students_public` (students without national ID), `v_grades_report`, `v_attendance_summary`, `v_attendance_daily`.
- **Triggers:** audit of grade, student, guardian and attendance changes, and user insert/update; `trg_grades_lock` and `trg_grades_lock_delete` (final grades are read-only except for `root`); `trg_grades_max_ins` and `trg_grades_max_upd`.
- **Procedures:** `sp_set_grade` (used by the app; checks the teacher's assignment), `sp_set_attendance` (only way to write attendance; checks teachers' classes), `sp_finalize_term` (admin).
- **DB accounts:** the five listed above plus `school_backup`.

## Features

See `PROGRESS.md` for test results and limitations.

| Feature | admin | registrar | teacher | guardian |
|---|---|---|---|---|
| Dashboard | yes | yes | yes | message only |
| View and search students | all | all | own classes | own children |
| Add and update student | yes | yes | no | no |
| Delete student (only without grades or attendance) | yes | no | no | no |
| Guardians: search, add, update | yes | yes | no | no |
| Delete guardian (only without students) | yes | no | no | no |
| View and search grades | all | no | own class and subject | own children |
| Add and edit grades | no | no | own class and subject | no |
| Finalize grades | yes | no | no | no |
| Attendance summary and search | all | all | own classes | own children |
| Record attendance | yes | yes | own classes | no |
| User management | yes | no | no | no |
| Audit and login logs | yes | no | no | no |

Security: bcrypt passwords; lockout after 5 failures; per-address login limit; sessions re-checked on every request and ended by logout or password reset (`session_version`); CSRF token; security headers and no-store caching; parameterized queries; server-side validation; AES-256-GCM national IDs with masking; audit triggers; least-privilege DB accounts.

## Setup, tests and backup

Follow `school_project/README.md` (it has Windows and macOS steps): virtual environment, then in `database/`: `00_accounts.py`, `01_schema.sql`, `02_security.sql`, `03_seed.py`; run `python app.py` from `app/`.

- Tests: `python tests/test_security.py` (needs a seeded database; run after any change).
- Backup: `python 04_backup_restore.py backup | restore <file> | demo` from `database/`.
- Demo users: `admin1`, `registrar1`, `teacher1`–`teacher12`, `guardian1`–`guardian90`; passwords are the `DEMO_*_PASSWORD` values in `.env`.

## Coding conventions

- All routes live in `app.py`, grouped under comment headers; keep this structure.
- SQL is written directly with `%s` parameters. Never build SQL from user input with string formatting.
- Every POST form includes the hidden `csrf` field; every protected route uses `@login_required(...)`.
- A new feature needs both an app permission check and a matching `GRANT` in `02_security.sql`.
- Lists use `fetch_page()` and `contains()` (paging and literal search).
- A new table or procedure needed for recovery should be added to `REQUIRED` in the backup script.
- Show users short Arabic messages; log database details with `app.logger`.
- Naming: `snake_case`; views `v_`, procedures `sp_`, triggers `trg_`, constraints `fk_`.
- UI text is Arabic; code, comments and documentation are English.
- The CSP header blocks inline JavaScript (`onclick`, `onsubmit`, `<script>` blocks). Put any script in `app/static/`.
- Database changes go into the numbered SQL files, so the other student can rebuild the same database.
- Shell scripts must keep LF line endings.

## Secrets

`school_project/.env` is never committed. Each computer creates its own with `python setup_env.py`; `.env.example` lists the settings. The repository is public, so treat everything committed as visible to anyone.

## Instructor requirements (summary of the PDF)

Team of up to 4. The idea must be realistic, unique and **approved by the instructor before work begins** (registration form: group number, title, brief idea, student names, IDs, roles, approval, signature, date). Submission and presentation: **Week 15**. Late submissions lose marks under the course policy.

Phases, to be completed in order:

1. **System Analysis** – 1.1 problem and objectives; 1.2 target users and scope; 1.3 functional and non-functional requirements.
2. **Database Design** – 2.1 entities, attributes, relationships; 2.2 ER diagram with cardinality and participation constraints; 2.3 relational schema with all primary keys, foreign keys and relationships.
3. **Database Implementation** – 3.1 create in an RDBMS; 3.2 all tables, constraints, relationships; 3.3 sample data.
4. **User Interface Design** – 4.1 interactive interfaces connected to the database; 4.2 any technology; 4.3 Add, Update, Delete and Search.
5. **Security Implementation** – 5.1 authentication and access control (users, roles, privileges); 5.2 data protection and privacy; 5.3 demonstrate backup and recovery; 5.4 demonstrate password encryption. Output must be documented and demonstrated.
6. **Testing and Evaluation** – 6.1 test all features; 6.2 verify security and access rules; 6.3 debug and finalize.

Deliverables:

1. **Project report**, sections in this order:
   1. Project title, team members, and introduction
   2. Problem statement and objectives
   3. Analysis and design documentation
   4. ER diagram and relational schema
   5. Screenshots of the database and user interfaces
   6. Description of the security measures implemented
   7. Conclusion and future recommendations
2. **Working prototype** connecting the UI to the database, with actual test data.
3. **Demo presentation**; every team member participates and explains their role.

Submission checklist: (1) idea approved, (2) requirements documented, (3) ER diagram, (4) relational schema with PK/FK, (5) database with constraints and sample data, (6) UI supports Add/Update/Delete/Search, (7) authentication and access control, (8) backup, recovery and password encryption demonstrated, (9) all features and security rules tested, (10) report with all seven sections, (11) prototype with test data, (12) every member ready to present their role.
