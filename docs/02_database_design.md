# Phase 2 – Database Design

School Data Management and Protection System (database `school_db`).
This document is based on `school_project/database/01_schema.sql`.

## 2.1 Entities, attributes and relationships

### Entities

Foreign keys are not listed here because the ER model shows them as relationships. The primary key is in **bold**.

| Entity | Description | Attributes |
|---|---|---|
| ROLE | The four user roles | **role_id**, role_name |
| USER | Login accounts of the web application | **user_id**, username, password_hash, full_name, failed_attempts, locked_until, is_active, session_version, created_at |
| TEACHER | Teacher records | **teacher_id**, full_name, national_id_enc, phone, email, hire_date |
| GUARDIAN | Parents or guardians of students | **guardian_id**, full_name, phone, national_id_enc, email |
| STUDENT | Student records | **student_id**, full_name, birth_date, gender, national_id_enc, enrolled_on, status |
| CLASS | School classes per academic year | **class_id**, class_name, grade_level, academic_year |
| SUBJECT | Subjects and their maximum grade | **subject_id**, subject_name, max_grade |
| ATTENDANCE | A student's attendance on one day | **attendance_id**, att_date, status, note |
| GRADE | A student's score in a subject for one term | **grade_id**, term, score, is_final, updated_at |
| AUDIT_LOG | History of data changes | **log_id**, table_name, record_id, action, old_value, new_value, db_user, app_user_id, changed_at |
| LOGIN_LOG | History of login attempts | **login_id**, username, success, ip_address, attempted_at |

There are 11 entities in the diagram. The twelfth table, `teaching_assignments`, implements the ternary relationship TEACHES.

### Relationships

| Relationship | Entities | Cardinality | Participation | Meaning |
|---|---|---|---|---|
| HAS_ROLE | ROLE – USER | 1:N | USER total, ROLE partial | Each user has exactly one role; a role may have many users. |
| TEACHER_ACCOUNT | USER – TEACHER | 1:1 | Both partial | A teacher may have one login account; an account belongs to at most one teacher. |
| GUARDIAN_ACCOUNT | USER – GUARDIAN | 1:1 | Both partial | A guardian may have one login account; an account belongs to at most one guardian. |
| RESPONSIBLE_FOR | GUARDIAN – STUDENT | 1:N | STUDENT total, GUARDIAN partial | Each student has exactly one guardian; a guardian has zero or more students. |
| ENROLLED_IN | CLASS – STUDENT | 1:N | STUDENT total, CLASS partial | Each student is in exactly one class; a class has zero or more students. |
| TEACHES | TEACHER – CLASS – SUBJECT | M:N:P | All partial | A teacher teaches a subject to a class. The same combination is stored once. |
| HAS_GRADE | STUDENT – GRADE | 1:N | GRADE total, STUDENT partial | Each grade belongs to one student. |
| FOR_SUBJECT | SUBJECT – GRADE | 1:N | GRADE total, SUBJECT partial | Each grade is for one subject. |
| ENTERED_BY | USER – GRADE | 1:N | Both partial | A grade may record the user who entered it. |
| HAS_ATTENDANCE | STUDENT – ATTENDANCE | 1:N | ATTENDANCE total, STUDENT partial | Each attendance record belongs to one student. |

Participation follows the database constraints: a `NOT NULL` foreign key gives total participation. The schema does not force the "one" side to have any related rows.

The database does not check that a user's role matches the teacher or guardian record linked to it.

## 2.2 ER diagram

![ER diagram](er_diagram.png)

Files: `er_diagram.png` (for the report) and `er_diagram.svg` (scalable).

## 2.3 Relational schema

### Mapping from the ER diagram

- Each entity becomes a table.
- Each 1:N relationship becomes a foreign key on the N side.
- Each 1:1 relationship becomes a unique, optional foreign key `user_id` in `teachers` and `guardians`.
- The ternary relationship TEACHES becomes the table `teaching_assignments`, with the surrogate key `assignment_id` and a unique constraint on the three foreign keys.

### Schema notation

**PK** = primary key (bold), *FK* = foreign key (italic, marked with `*`).

- roles (**role_id**, role_name)
- users (**user_id**, username, password_hash, *role_id\**, full_name, failed_attempts, locked_until, is_active, session_version, created_at)
- classes (**class_id**, class_name, grade_level, academic_year)
- subjects (**subject_id**, subject_name, max_grade)
- teachers (**teacher_id**, *user_id\**, full_name, national_id_enc, phone, email, hire_date)
- guardians (**guardian_id**, *user_id\**, full_name, phone, national_id_enc, email)
- students (**student_id**, full_name, birth_date, gender, national_id_enc, *class_id\**, *guardian_id\**, enrolled_on, status)
- teaching_assignments (**assignment_id**, *teacher_id\**, *class_id\**, *subject_id\**)
- grades (**grade_id**, *student_id\**, *subject_id\**, term, score, is_final, *entered_by\**, updated_at)
- attendance (**attendance_id**, *student_id\**, att_date, status, note)
- audit_log (**log_id**, table_name, record_id, action, old_value, new_value, db_user, app_user_id, changed_at)
- login_log (**login_id**, username, success, ip_address, attempted_at)

### Foreign keys

| Foreign key | References | Required | On delete |
|---|---|---|---|
| users.role_id | roles.role_id | Yes | RESTRICT (default) |
| teachers.user_id | users.user_id | No | SET NULL |
| guardians.user_id | users.user_id | No | SET NULL |
| students.class_id | classes.class_id | Yes | RESTRICT (default) |
| students.guardian_id | guardians.guardian_id | Yes | RESTRICT (default) |
| teaching_assignments.teacher_id | teachers.teacher_id | Yes | CASCADE |
| teaching_assignments.class_id | classes.class_id | Yes | RESTRICT (default) |
| teaching_assignments.subject_id | subjects.subject_id | Yes | CASCADE |
| grades.student_id | students.student_id | Yes | RESTRICT |
| grades.subject_id | subjects.subject_id | Yes | RESTRICT (default) |
| grades.entered_by | users.user_id | No | SET NULL |
| attendance.student_id | students.student_id | Yes | RESTRICT |

`audit_log.app_user_id` and `login_log.username` refer to users logically but are deliberately not foreign keys, so log entries are independent of the records they describe.

### Table definitions

#### roles

The four user roles.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| role_id | TINYINT | PK | No |  |
| role_name | VARCHAR(30) | UQ | No |  |

#### users

Login accounts of the web application.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| user_id | INT | PK | No |  |
| username | VARCHAR(50) | UQ | No |  |
| password_hash | VARCHAR(100) |  | No |  |
| role_id | TINYINT | FK | No |  |
| full_name | VARCHAR(100) |  | No |  |
| failed_attempts | TINYINT |  | No | default 0 |
| locked_until | DATETIME |  | Yes |  |
| is_active | BOOLEAN |  | No | default TRUE |
| session_version | INT |  | No | default 0 |
| created_at | TIMESTAMP |  | No | default CURRENT_TIMESTAMP |

#### classes

School classes per academic year.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| class_id | INT | PK | No |  |
| class_name | VARCHAR(50) |  | No |  |
| grade_level | TINYINT |  | No | check grade_level BETWEEN 1 AND 12 |
| academic_year | VARCHAR(9) |  | No |  |

Unique constraint: (class_name, academic_year).

#### subjects

Subjects and their maximum grade.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| subject_id | INT | PK | No |  |
| subject_name | VARCHAR(80) | UQ | No |  |
| max_grade | DECIMAL(5,2) |  | No | default 100 |

#### teachers

Teacher records.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| teacher_id | INT | PK | No |  |
| user_id | INT | FK, UQ | Yes |  |
| full_name | VARCHAR(100) |  | No |  |
| national_id_enc | VARBINARY(255) |  | Yes |  |
| phone | VARCHAR(20) |  | Yes |  |
| email | VARCHAR(100) | UQ | Yes |  |
| hire_date | DATE |  | No |  |

#### guardians

Parents or guardians of students.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| guardian_id | INT | PK | No |  |
| user_id | INT | FK, UQ | Yes |  |
| full_name | VARCHAR(100) |  | No |  |
| phone | VARCHAR(20) |  | No |  |
| national_id_enc | VARBINARY(255) |  | Yes |  |
| email | VARCHAR(100) |  | Yes |  |

#### students

Student records.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| student_id | INT | PK | No |  |
| full_name | VARCHAR(100) |  | No |  |
| birth_date | DATE |  | No |  |
| gender | ENUM('M','F') |  | No |  |
| national_id_enc | VARBINARY(255) |  | Yes |  |
| class_id | INT | FK | No |  |
| guardian_id | INT | FK | No |  |
| enrolled_on | DATE |  | No | default (CURRENT_DATE) |
| status | ENUM('active','graduated','withdrawn') |  | No | default 'active' |

#### teaching_assignments

Which teacher teaches which subject to which class.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| assignment_id | INT | PK | No |  |
| teacher_id | INT | FK | No |  |
| class_id | INT | FK | No |  |
| subject_id | INT | FK | No |  |

Unique constraint: (teacher_id, class_id, subject_id).

#### grades

A student's score in a subject for one term.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| grade_id | INT | PK | No |  |
| student_id | INT | FK | No |  |
| subject_id | INT | FK | No |  |
| term | TINYINT |  | No | check term IN (1,2) |
| score | DECIMAL(5,2) |  | No | check score >= 0 |
| is_final | BOOLEAN |  | No | default FALSE |
| entered_by | INT | FK | Yes |  |
| updated_at | TIMESTAMP |  | No | default CURRENT_TIMESTAMP |

Unique constraint: (student_id, subject_id, term).

#### attendance

A student's attendance on one day.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| attendance_id | INT | PK | No |  |
| student_id | INT | FK | No |  |
| att_date | DATE |  | No |  |
| status | ENUM('present','absent','late','excused') |  | No |  |
| note | VARCHAR(200) |  | Yes |  |

Unique constraint: (student_id, att_date).

#### audit_log

History of data changes.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| log_id | BIGINT | PK | No |  |
| table_name | VARCHAR(50) |  | No |  |
| record_id | INT |  | No |  |
| action | ENUM('INSERT','UPDATE','DELETE') |  | No |  |
| old_value | VARCHAR(255) |  | Yes |  |
| new_value | VARCHAR(255) |  | Yes |  |
| db_user | VARCHAR(100) |  | No |  |
| app_user_id | INT |  | Yes |  |
| changed_at | TIMESTAMP |  | No | default CURRENT_TIMESTAMP |

#### login_log

History of login attempts.

| Column | Type | Key | Null | Default / check |
|---|---|---|---|---|
| login_id | BIGINT | PK | No |  |
| username | VARCHAR(50) |  | No |  |
| success | BOOLEAN |  | No |  |
| ip_address | VARCHAR(45) |  | Yes |  |
| attempted_at | TIMESTAMP |  | No | default CURRENT_TIMESTAMP |

### Indexes

| Index | Table (columns) |
|---|---|
| idx_students_name | students (full_name) |
| idx_students_class | students (class_id) |
| idx_att_date | attendance (att_date) |
| idx_grades_student | grades (student_id) |
| idx_audit_table | audit_log (table_name, record_id) |

### Rules enforced by triggers

Defined in `02_security.sql`:

- A score cannot be higher than the subject's `max_grade`.
- A finalized grade cannot be changed or deleted, except by the database administrator (`root`).
- Changes to grades, students, guardians, attendance and user accounts are written to `audit_log` (bulk sample data inserts of guardians and attendance are not).
- A teacher can record attendance only for students of their own classes (`sp_set_attendance`).

### Views

| View | Purpose |
|---|---|
| v_students_public | Student list without the national ID |
| v_grades_report | Grades with student and subject names |
| v_attendance_summary | Present, absent, late and excused days for each student |
| v_attendance_daily | Attendance of each student by date |
