# Phase 5 – Security Demonstration

School Data Management and Protection System. All output below was captured on 2026-11-29 on Windows 10 with MariaDB 11.4.14 and synthetic data.

To repeat it, run these from `school_project/` on a seeded database:

```text
python tests/security_demo.py
python database/04_backup_restore.py demo
```

The first command does not change school data (it temporarily locks and finalizes test items, then restores them, and adds log entries). The second **drops the attendance table** and restores it; it asks for confirmation.

## 5.1 User authentication and access control

Users log in with a username and password. Each user has one of four roles. Access is checked twice: by the web application, and by a separate database account for each role (`00_accounts.py`, `02_security.sql`).

### Users and roles

```text
admin: 1 users
guardian: 90 users
registrar: 1 users
teacher: 12 users
```

### Privileges of one database account

The teacher account can only read through views and a few tables, and can change data only through two procedures.

```text
GRANT SELECT ON `school_db`.`v_grades_report` TO `school_teacher`@`localhost`
GRANT SELECT ON `school_db`.`v_attendance_summary` TO `school_teacher`@`localhost`
GRANT SELECT ON `school_db`.`v_students_public` TO `school_teacher`@`localhost`
GRANT SELECT ON `school_db`.`v_attendance_daily` TO `school_teacher`@`localhost`
GRANT SELECT ON `school_db`.`classes` TO `school_teacher`@`localhost`
GRANT SELECT ON `school_db`.`subjects` TO `school_teacher`@`localhost`
GRANT SELECT ON `school_db`.`teaching_assignments` TO `school_teacher`@`localhost`
GRANT EXECUTE ON PROCEDURE `school_db`.`sp_set_grade` TO `school_teacher`@`localhost`
GRANT EXECUTE ON PROCEDURE `school_db`.`sp_set_attendance` TO `school_teacher`@`localhost`
```

### Actions refused by the database

```text
[school_teacher] SELECT COUNT(*) FROM v_students_public
    -> ALLOWED
[school_teacher] UPDATE grades SET score = 100
    -> REFUSED: error 1142: UPDATE command denied to user 'school_teacher'@'localhost' for table `school_db`.`grades`
[school_teacher] DELETE FROM students
    -> REFUSED: error 1142: DELETE command denied to user 'school_teacher'@'localhost' for table `school_db`.`students`
[school_registrar] SELECT * FROM grades
    -> REFUSED: error 1142: SELECT command denied to user 'school_registrar'@'localhost' for table `school_db`.`grades`
[school_guardian] SELECT * FROM guardians
    -> REFUSED: error 1142: SELECT command denied to user 'school_guardian'@'localhost' for table `school_db`.`guardians`
[school_admin] DELETE FROM audit_log
    -> REFUSED: error 1142: DELETE command denied to user 'school_admin'@'localhost' for table `school_db`.`audit_log`
[school_admin] DROP TABLE students
    -> REFUSED: error 1142: DROP command denied to user 'school_admin'@'localhost' for table `school_db`.`students`
```

### Web pages by role

200 means the page opened; 403 means access was refused. For this table the script prepares each session directly; logging in is shown in the lockout example.

```text
role          /students     /grades  /guardians      /users      /audit
admin               200         200         200         200         200
registrar           200         403         200         403         403
teacher             200         200         403         403         403
guardian            200         200         403         403         403
```

### Account lockout

Five wrong passwords lock the account for 15 minutes. The times shown are from the test computer's clock. An address with 30 failures in 15 minutes is also blocked (tested in the automated tests).

```text
correct password: logged in
wrong password, attempt 1: refused
wrong password, attempt 2: refused
wrong password, attempt 3: refused
wrong password, attempt 4: refused
wrong password, attempt 5: refused
locked until: 2026-11-29 01:20:33
correct password while locked: refused
account unlocked again
```

## 5.2 Data protection and privacy

### Encryption and masking of national IDs

National IDs are encrypted with AES-256-GCM in the application (`national_id.py`). The key stays in the application's settings and is not sent to the database. Only a masked form is displayed.

```text
student 1 stored value (38 bytes, AES-256-GCM): 6529c9fc5db99766623621e85f5b55002cfafea6bab4d478...
shown in the application: 1XXXXXX853
```

### View that hides the national ID

```text
v_students_public columns: student_id, full_name, birth_date, gender, class_id, class_name, status, guardian_id
```

### Audit log

Triggers record changes with the database account that made them. This example was made by `root` and rolled back afterwards.

```text
audit entry: grades | 1 | UPDATE | score=62.00,final=1,student=1,subject=6,term=1 | root@localhost
[school_teacher] CALL sp_set_grade(1,8,1,50,4)
    -> REFUSED: error 1644: Teacher is not assigned to this class and subject
[school_teacher] UPDATE grades SET is_final = 0
    -> REFUSED: error 1142: UPDATE command denied to user 'school_teacher'@'localhost' for table `school_db`.`grades`
```

### Finalized grades

```text
[school_teacher] CALL sp_set_grade(1,8,1,0,3)
    -> REFUSED: error 1644: Grade is finalized and cannot be modified
score unchanged: True
grade returned to draft
```

The database administrator (`root`) can still correct a finalized grade, and the correction is audited.

### SQL injection

Queries use parameters, so input is treated as text.

```text
login with "admin1' OR '1'='1": refused
```

Other measures, covered by the automated tests: CSRF tokens, sessions that end at logout or password reset, no browser caching of pages, and server-side input validation.

## 5.3 Backup and recovery

`04_backup_restore.py` creates a compressed dump with a read-only backup account, rejects incomplete files, saves the current database before restoring, and re-applies the procedure privileges.

The `demo` command counts the rows, makes a backup, drops the attendance table, restores the database and compares the counts. Output from the run of the detailed backup checks (temporary server, same version):

```text
[1] before: {'attendance': 4800, 'audit_log': 2264, 'classes': 12, 'grades': 1920, 'guardians': 90, 'login_log': 0, 'roles': 4, 'students': 240, 'subjects': 8, 'teachers': 12, 'teaching_assignments': 96, 'users': 104, 'views': 4, 'triggers': 18, 'procedures': 3}
[2] simulating a disaster: DROP TABLE attendance
[3] restoring...
[4] after:  {'attendance': 4800, 'audit_log': 2264, 'classes': 12, 'grades': 1920, 'guardians': 90, 'login_log': 0, 'roles': 4, 'students': 240, 'subjects': 8, 'teachers': 12, 'teaching_assignments': 96, 'users': 104, 'views': 4, 'triggers': 18, 'procedures': 3}
Recovery check passed: all row and object counts match.
```

Backup files are not encrypted and do not contain database accounts, privileges or the encryption key. Keep them and `.env` protected.

## 5.4 Password encryption

Passwords are protected with **bcrypt hashing**. Hashing is one-way: a password cannot be decrypted. At login the entered password is checked against the stored hash. Each hash has its own random salt. The hashes below are shortened.

```text
teacher1: $2b$10$kKFELbUwzDvR1GhZvYC4fO... (60 characters)
teacher2: $2b$10$T05/zQOpLlGM9.8cY44xzu... (60 characters)
teacher1 and teacher2 share a demo password; stored hashes differ: True
correct password verifies: True
wrong password verifies: False
```

## Known limitations

- Which teacher or guardian may see which rows is enforced by the application; users of the same role share one database account.
- `root` can change final grades and logs; the admin account can modify user accounts.
- Failed-login limits can be abused to block logins for a short time.
- The system is a local prototype without HTTPS.

Screenshots for the report still need to be taken by the team.
