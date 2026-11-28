# Phase 6 – Test Results

Run on 2026-11-29. Windows 10, Python 3.12, MariaDB 11.4.14, synthetic data.

"Pass" means the behaviour in the third column was observed.

## Summary

| Test set | How it was run | Database | Total | Passed | Failed |
|---|---|---|---|---|---|
| A. Features and security rules | `python tests/test_security.py` (automated) | Project database on a team computer | 120 | 120 | 0 |
| B. Backup and recovery | Automated script | Temporary server, same version | 22 | 22 | 0 |
| C. Interface | Automated headless Microsoft Edge | Temporary server, same version | 34 | 34 | 0 |
| D. Manual checks | By the team | | 12 | not yet run | |

Sets B and C use temporary scripts that are not in the repository, because set B deletes the database. To show backup and recovery, use `04_backup_restore.py demo`.

Not tested: macOS, MySQL, XAMPP, other browsers, and performance or load.

Problems found and fixed during earlier development are listed in `PROGRESS.md`.

## A. Features and security rules

| ID | Area | Expected behaviour | Result |
|---|---|---|---|
| T001 | Authentication | admin login | Pass |
| T002 | Authentication | wrong password rejected | Pass |
| T003 | Authentication | SQL injection in login fails | Pass |
| T004 | Authentication | very long password handled | Pass |
| T005 | Authentication | very long username handled | Pass |
| T006 | Authentication | POST without CSRF token refused | Pass |
| T007 | Authentication | CSRF token required for new visitors | Pass |
| T008 | Authentication | password stored as bcrypt hash | Pass |
| T009 | Access rules | registrar blocked from audit log | Pass |
| T010 | Access rules | registrar cannot delete a student | Pass |
| T011 | Access rules | teacher blocked from audit log | Pass |
| T012 | Access rules | teacher cannot delete a student | Pass |
| T013 | Access rules | guardian blocked from audit log | Pass |
| T014 | Access rules | guardian cannot delete a student | Pass |
| T015 | Access rules | guardian blocked from add student | Pass |
| T016 | Access rules | teacher blocked from add student | Pass |
| T017 | Access rules | registrar blocked from grades | Pass |
| T018 | Access rules (data isolation) | guardian sees exactly their own children | Pass |
| T019 | Access rules (data isolation) | teacher sees only students of own classes | Pass |
| T020 | Access rules (data isolation) | teacher cannot edit another class's grade | Pass |
| T021 | Students: add, search, update | add student | Pass |
| T022 | Students: add, search, update | new student visible on the first list page | Pass |
| T023 | Students: add, search, update | search finds the student | Pass |
| T024 | Students: add, search, update | SQL injection in search returns nothing | Pass |
| T025 | Students: add, search, update | national ID stored encrypted | Pass |
| T026 | Students: add, search, update | national ID shown masked | Pass |
| T027 | Students: add, search, update | update student | Pass |
| T028 | Students: add, search, update | invalid update refused | Pass |
| T029 | Grades | teacher edits own grade | Pass |
| T030 | Grades | audit records database account and web user | Pass |
| T031 | Grades | score 500 refused | Pass |
| T032 | Grades | score -1 refused | Pass |
| T033 | Grades | score abc refused | Pass |
| T034 | Grades | final grade has no edit box | Pass |
| T035 | Grades | final grade cannot be changed in the app | Pass |
| T036 | Grades | final grade cannot be changed through the procedure | Pass |
| T037 | Delete rule | student with grades cannot be deleted | Pass |
| T038 | Delete rule | student without records can be deleted | Pass |
| T039 | Delete rule | delete has a confirmation message | Pass |
| T040 | Database privileges | teacher refused: UPDATE grades SET is_final=0 | Pass |
| T041 | Database privileges | teacher refused: UPDATE grades SET score=1 | Pass |
| T042 | Database privileges | teacher refused: DELETE FROM students | Pass |
| T043 | Database privileges | teacher refused: SELECT national_id_enc FROM students | Pass |
| T044 | Database privileges | teacher refused: INSERT INTO audit_log(table_name,record_id,ac | Pass |
| T045 | Database privileges | guardian refused: SELECT * FROM guardians | Pass |
| T046 | Database privileges | guardian refused: UPDATE v_grades_report SET score=100 | Pass |
| T047 | Database privileges | registrar refused: SELECT * FROM grades | Pass |
| T048 | Database privileges | admin refused: DELETE FROM audit_log | Pass |
| T049 | Database privileges | admin refused: UPDATE grades SET score=1 | Pass |
| T050 | Database privileges | admin refused: DROP TRIGGER trg_grades_lock | Pass |
| T051 | Database privileges | auth refused: UPDATE users SET role_id=1 | Pass |
| T052 | Lockout and sessions | account locked after 5 failures | Pass |
| T053 | Lockout and sessions | login works after unlock | Pass |
| T054 | Lockout and sessions | disabled user loses the open session | Pass |
| T055 | Guardians | registrar adds guardian | Pass |
| T056 | Guardians | guardian national ID encrypted and decryptable by the app | Pass |
| T057 | Guardians | guardian ID shown masked | Pass |
| T058 | Guardians | guardian search | Pass |
| T059 | Guardians | guardian update | Pass |
| T060 | Guardians | invalid guardian refused: full_name | Pass |
| T061 | Guardians | invalid guardian refused: phone | Pass |
| T062 | Guardians | invalid guardian refused: email | Pass |
| T063 | Guardians | invalid guardian refused: national_id | Pass |
| T064 | Guardians | teacher blocked from guardians | Pass |
| T065 | Guardians | guardian blocked from guardians | Pass |
| T066 | Guardians | registrar cannot delete guardian | Pass |
| T067 | Guardians | guardian with students cannot be deleted | Pass |
| T068 | User management | registrar blocked from user management | Pass |
| T069 | User management | teacher blocked from user management | Pass |
| T070 | User management | guardian blocked from user management | Pass |
| T071 | User management | user refused: short password | Pass |
| T072 | User management | user refused: long password | Pass |
| T073 | User management | user refused: bad username | Pass |
| T074 | User management | user refused: bad role | Pass |
| T075 | User management | user refused: guardian role without record | Pass |
| T076 | User management | user refused: duplicate username | Pass |
| T077 | User management | admin creates guardian user linked to record | Pass |
| T078 | User management | new password stored as bcrypt | Pass |
| T079 | User management | new user can log in | Pass |
| T080 | User management | password reset ends open session | Pass |
| T081 | User management | old password refused, new accepted | Pass |
| T082 | User management | admin unlocks account | Pass |
| T083 | User management | deactivated user loses session and cannot log in | Pass |
| T084 | User management | admin cannot deactivate own account | Pass |
| T085 | User management | new teacher user gets a teacher record and sees no students | Pass |
| T086 | Sessions | copied cookie refused after logout | Pass |
| T087 | Sessions | pages are not cached | Pass |
| T088 | Adding grades | grade form lists student without grade | Pass |
| T089 | Adding grades | new grade 500 refused | Pass |
| T090 | Adding grades | new grade -1 refused | Pass |
| T091 | Adding grades | new grade abc refused | Pass |
| T092 | Adding grades | teacher adds term 2 grade | Pass |
| T093 | Adding grades | second add does not overwrite | Pass |
| T094 | Adding grades | teacher cannot use another assignment | Pass |
| T095 | Adding grades | admin cannot add grades | Pass |
| T096 | Adding grades | registrar cannot add grades | Pass |
| T097 | Adding grades | guardian cannot add grades | Pass |
| T098 | Attendance | teacher records attendance | Pass |
| T099 | Attendance | teacher corrects attendance | Pass |
| T100 | Attendance | registrar records attendance | Pass |
| T101 | Attendance | admin records attendance | Pass |
| T102 | Attendance | invalid status ignored | Pass |
| T103 | Attendance | future date refused | Pass |
| T104 | Attendance | guardian cannot record attendance | Pass |
| T105 | Attendance | teacher blocked from another class | Pass |
| T106 | Attendance | procedure blocks teacher for another class | Pass |
| T107 | Attendance | attendance change audited with database account | Pass |
| T108 | Attendance | guardian change audited | Pass |
| T109 | Attendance | teacher refused: UPDATE attendance SET status='present' | Pass |
| T110 | Attendance | registrar refused: UPDATE attendance SET status='present' | Pass |
| T111 | Attendance | admin refused: DELETE FROM attendance | Pass |
| T112 | Attendance | guardian refused: SELECT * FROM v_attendance_daily | Pass |
| T113 | Finalizing grades | teacher cannot finalize | Pass |
| T114 | Finalizing grades | registrar cannot finalize | Pass |
| T115 | Finalizing grades | guardian cannot finalize | Pass |
| T116 | Finalizing grades | finalize page lists the class | Pass |
| T117 | Finalizing grades | admin finalizes class term | Pass |
| T118 | Finalizing grades | finalized grade unchanged | Pass |
| T119 | Login limit | address blocked after many failures | Pass |
| T120 | Login limit | other addresses unaffected | Pass |

## B. Backup and recovery

| ID | Area | Expected behaviour | Result |
|---|---|---|---|
| B01 | Backup and recovery | backup succeeds with the limited backup account | Pass |
| B02 | Backup and recovery | backup contains procedures, triggers, views | Pass |
| B03 | Backup and recovery | backup contains no plain national ID key | Pass |
| B04 | Backup and recovery | wrong backup password fails and leaves no file | Pass |
| B05 | Backup and recovery | password not echoed | Pass |
| B06 | Backup and recovery | corrupt file refused, database untouched | Pass |
| B07 | Backup and recovery | truncated file refused, database untouched | Pass |
| B08 | Backup and recovery | without a procedure file refused, database untouched | Pass |
| B09 | Backup and recovery | nonexistent file refused, database untouched | Pass |
| B10 | Backup and recovery | restore without 'yes' is cancelled | Pass |
| B11 | Backup and recovery | restore after dropped table and damaged data succeeds | Pass |
| B12 | Backup and recovery | all table checksums identical (including Arabic text and encrypted IDs) | Pass |
| B13 | Backup and recovery | triggers, procedures, views and foreign key rules identical | Pass |
| B14 | Backup and recovery | account privileges identical, including EXECUTE on procedures | Pass |
| B15 | Backup and recovery | damaged database still saved first, marked partial | Pass |
| B16 | Backup and recovery | healthy database saved first as a complete backup | Pass |
| B17 | Backup and recovery | a partial backup cannot be restored by mistake | Pass |
| B18 | Backup and recovery | teacher can save a grade through the app after restore | Pass |
| B19 | Backup and recovery | restore works when the whole database was dropped | Pass |
| B20 | Backup and recovery | demo command passes | Pass |
| B21 | Backup and recovery | shell shortcut works in Git Bash | Pass |
| B22 | Backup and recovery | no temporary or partial files left | Pass |

## C. Interface

| ID | Area | Expected behaviour | Result |
|---|---|---|---|
| U01 | Interface, all roles | registrar dashboard | Pass |
| U02 | Interface, all roles | registrar adds student, success message, listed first | Pass |
| U03 | Interface, all roles | edit form shows masked ID | Pass |
| U04 | Interface, all roles | update saved | Pass |
| U05 | Interface, all roles | search finds one row | Pass |
| U06 | Interface, all roles | page 1 has 100 rows | Pass |
| U07 | Interface, all roles | next page works | Pass |
| U08 | Interface, all roles | admin deletes new student after confirming | Pass |
| U09 | Interface, all roles | deleting a student with records shows explanation | Pass |
| U10 | Interface, all roles | admin grades page | Pass |
| U11 | Interface, all roles | admin attendance page | Pass |
| U12 | Interface, all roles | audit page shows database accounts | Pass |
| U13 | Interface, all roles | audit page fits the window | Pass |
| U14 | Interface, all roles | teacher saves a grade | Pass |
| U15 | Interface, all roles | teacher gets 403 page | Pass |
| U16 | Interface, all roles | guardian sees only a few rows, no delete buttons | Pass |
| U17 | Interface, all roles | guardian grades read-only | Pass |
| U18 | Interface, all roles | guardian attendance | Pass |
| U19 | Interface, all roles | logged out: protected page redirects to login | Pass |
| U20 | Interface, all roles | no Content-Security-Policy violations | Pass |
| U21 | New screens | add guardian | Pass |
| U22 | New screens | create user | Pass |
| U23 | New screens | guardian delete asks for confirmation | Pass |
| U24 | New screens | finalize asks for confirmation; cancel keeps draft | Pass |
| U25 | New screens | finalize works | Pass |
| U26 | New screens | teacher saves attendance | Pass |
| U27 | New screens | teacher adds grade | Pass |
| U28 | New screens | no Content-Security-Policy violations | Pass |
| U29 | Delete dialog | new student listed with delete button | Pass |
| U30 | Delete dialog | confirmation dialog appears | Pass |
| U31 | Delete dialog | Cancel keeps the student | Pass |
| U32 | Delete dialog | second dialog appears | Pass |
| U33 | Delete dialog | OK deletes the student | Pass |
| U34 | Delete dialog | no blocked-script errors | Pass |

## D. Manual checks (to be completed by the team)

Fill in the last three columns from your own run. Take screenshots for the report.

| ID | User | Action | Expected result | Actual result | Pass/Fail | Tester and date |
|---|---|---|---|---|---|---|
| M01 | admin1 | Log in, open the dashboard and audit log | Figures and log entries are shown | | | |
| M02 | registrar1 | Add a guardian, then a student linked to that guardian | Both appear in their lists | | | |
| M03 | registrar1 | Search for the new student and change the name | The new name is shown | | | |
| M04 | admin1 | Delete the new student and confirm | Student removed; audit entry exists | | | |
| M05 | admin1 | Try to delete a student who has grades | Refused with a message | | | |
| M06 | teacher1 | Record attendance for one class | Success message; values remain after reload | | | |
| M07 | teacher1 | Add a term 2 grade, then edit it | Saved values are shown | | | |
| M08 | admin1 | Finalize that class and term | Grades marked final | | | |
| M09 | teacher1 | Try to edit the finalized grade; open /users | No edit box; page /users gives 403 | | | |
| M10 | guardian1 | View students, grades and attendance | Only own children; read-only | | | |
| M11 | admin1 | Create a user, deactivate it, try to log in with it | Login refused | | | |
| M12 | database administrator | Run the backup demo | Recovery check passed | | | |
