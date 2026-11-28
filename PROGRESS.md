# PROGRESS

Last updated: 2026-11-29 – Phase 2 of the work plan (bug fixes and security) finished.

## Summary

All core features now exist and pass their tests on MariaDB 11.4.14 on Windows. Not tested on macOS, MySQL or XAMPP. The report and presentation have not been started (on purpose, for now).

## Where work stopped (2026-11-29)

- Repository: https://github.com/yazeed-alqurashi/SEC2203T_Project (**public**, started from a single clean commit without secrets or the instructor's PDF). Earlier history is kept in a private backup repository.
- Added: guardian management, adding grades, recording attendance, finalizing grades, user management, and further security fixes (below).
- Tests: `tests/test_security.py` **120 passed, 0 failed**; browser check of the new screens 8 passed; earlier role walkthrough passed.
- Windows setup verified with portable MariaDB 11.4.14: database rebuilt with the current schema, 120/120 tests pass, backup `demo` passed, login page loads.
- Not yet done: macOS setup.

### Security demonstration and test results (2026-11-29)

- `school_project/tests/security_demo.py`: live demonstration of requirements 5.1, 5.2 and 5.4.
- `docs/03_security_demonstration.md`: captured output and explanation. `docs/04_test_results.md`: results table.
- Run: automated tests 120/120 (project database), backup checks 22/22 and browser checks 34/34 (temporary server).
- Still to do: manual checks M01-M12 in the results table, screenshots, and the live demonstration by the team.

### Security changes in this round
- National IDs: AES-256-GCM in the application (`national_id.py`); the key is no longer sent to the database.
- Logout and password reset end all of that user's sessions (`users.session_version`).
- 30 failed logins from one address in 15 minutes block that address temporarily.
- Pages are sent with `Cache-Control: no-store`.
- Attendance is written only through `sp_set_attendance`; guardians and attendance are audited.

## Course Phase 1 and Phase 2 documents (2026-11-29)

Drafts written from the current schema and features. **Both students must review them.** The PDF's "Phase 2" is Database Design; the "Phase 2 fix log" below refers to the bug-fix stage of the work plan.

- `docs/01_system_analysis.md`: problem, objectives, users, scope, functional and non-functional requirements.
- `docs/02_database_design.md`: entities, relationships, participation, relational schema, constraints.
- `docs/er_diagram.png` / `.svg`: ER diagram (Chen notation).
- Checked: all 12 tables parsed from `01_schema.sql`; all non-foreign-key attributes appear in the diagram; image viewed. Mermaid or Word export not made. The documents were generated or written once, so update them by hand if the schema changes.
- Confirm with the instructor that this ER notation is accepted.

## Phase 2 fix log

"Bugs" refers to the numbers in the initial review (2026-11-28). A baseline run of the original code on MariaDB confirmed bugs 3, 4, 6, 12, 13, 14 and 18, and showed that its backup reported success while leaving out the stored procedures.

| Fix | Bugs | What changed | Checks run |
|---|---|---|---|
| 1. Secrets | 1, 11 | No default keys or passwords; `.env` created by `setup_env.py`; accounts created by `00_accounts.py`; app refuses to start without a 32+ character `SECRET_KEY` | 13 pass |
| 2. Sessions | 16 | User's role and active state re-read on every request | 7 pass |
| 3. Login | 8, 9, 18 | Long passwords and usernames fail normally; one message for all failures; dummy hash check for unknown users; failures counted in one statement | 17 pass |
| 4. CSRF | 10 | Token required; non-English input no longer crashes | 8 pass |
| 5. Data isolation | 20, 21 (dashboard) | One rule limits teachers to own classes and guardians to own children | 19 pass |
| 6. Privileges | 13 | Per-table grants for admin; teacher changes grades only through `sp_set_grade`; unused rights removed | 10 groups pass |
| 7. Grade protection | 3, 4 | Final grades cannot be changed, unlocked or deleted except by root; maximum checked on update; procedure checks teacher assignment | 18 pass |
| 8. Audit | 6, 15 (partly), 19 | `USER()` recorded; student, grade and user-account changes logged; audit page shows database account and fits the window | 11 pass |
| 9. Delete dialog | 2 | Confirmation moved to `static/confirm.js`; security header unchanged | 6 pass (headless Edge) |
| 10. Delete rule | 2 | Grades and attendance foreign keys are `ON DELETE RESTRICT` (approved by the student); missing record gives 404 | 9 pass |
| 11. CRUD and search | 5, 12, 17 | Paging (100 rows, newest students first); literal `%` and `_`; server-side validation; no raw database errors; masked ID shown as text | 44 pass |
| 12. Backup | 7, 23, 24 | Python script for Windows/macOS; backup account can read procedures; incomplete files rejected; current data saved before restore; procedure rights re-applied | 22 pass |
| Tests and docs | 22, 25 | `tests/test_security.py` rewritten; README updated; `.gitattributes` added | see below |

## Final test results (2026-11-29)

Environment: Windows 10, Python 3.12.10, MariaDB 11.4.14, Flask 3.1.3, PyMySQL 1.2.4, bcrypt 5.0.0, Faker 40.63.0.

| Check | Result |
|---|---|
| `tests/test_security.py` | 54 passed, 0 failed; repeatable; student, grade, attendance, user, class and guardian tables unchanged afterwards (checksums) |
| Negative control (teacher given direct grade rights) | 2 tests failed, as expected |
| Per-fix checks above, rerun on a freshly built database | All pass |
| Browser walkthrough of all four roles (headless Edge) | 20 pass, plus 6 for the delete dialog; no security-header violations |
| Clean clone: new virtual environment, `setup_env.py`, four database steps, backup demo, tests, `python app.py` | All succeeded. The `mysql` commands were run with extra host, port and SSL options for the test server, without the interactive `-p` prompt |

The per-fix and browser check scripts were temporary and are not in the repository. `tests/test_security.py` covers the main rules; it does not cover backup (use the `demo` command) or the browser dialog.

## Remaining issues and limitations

1. Which individual teacher or guardian may see which rows is enforced by the application only; they share one database account per role, and someone with its password could read all rows through the views or act as another teacher in the procedures.
2. `@app_user_id` in the audit log can be set by a direct database user; `db_user` cannot.
3. `root` can change final grades and logs; the admin account can modify `users`.
4. Account and address limits can be abused to block logins temporarily.
5. Flask development server, plain HTTP, no `Secure` cookie flag (local prototype).
6. Backups are not encrypted and do not include accounts, privileges or `DATA_KEY`.
7. Forms lose typed values after some validation errors.
8. No screens for classes, subjects, teaching assignments or detailed teacher data. A teacher account created in the app has no classes until assigned in the database.
9. A user's role cannot be changed in the app (create a new account instead).

## Requirement status

Done = verified on the test server. Partial = incomplete or not yet shown in the required form.

| Requirement | Status | Notes |
|---|---|---|
| 1.1–1.3 Analysis (problem, users, scope, requirements) | Partial | Draft in `docs/`; team review needed |
| 2.1 Entities and relationships | Partial | Draft in `docs/`; team review needed |
| 2.2 ER diagram | Partial | Draft in `docs/`; team review needed |
| 2.3 Relational schema document | Partial | Draft in `docs/`; team review needed |
| 3.1–3.3 Database, constraints, sample data | Done | MariaDB only |
| 4.1–4.2 Interfaces and technology | Done | |
| 4.3 Add, Update, Delete, Search | Done | All four for students; see gaps |
| 5.1 Authentication and access control | Done | See limitations |
| 5.2 Data protection and privacy | Done | See limitations |
| 5.3 Backup and recovery demonstrated | Partial | Works in testing; must be demonstrated and documented by the team |
| 5.4 Password encryption demonstrated | Partial | bcrypt verified; demonstration pending |
| 6.1–6.2 Test features and security rules | Partial | Automated tests pass; results needed in the report |
| 6.3 Debug and finalize | Partial | |
| Report (7 sections) | Missing | |
| Working prototype with test data | Partial | Must run on the demo computer |
| Presentation | Missing | |

Submission checklist: 1 unknown (approval); 10 missing; 2, 3, 4, 8, 9, 11 partial; 5, 6, 7 done on the test server; 12 unknown.

## Next tasks, in priority order

1. The second student accepts the collaborator invitation, clones, sets up on macOS and records results.
2. Both review the documents in `docs/`.
3. Record test evidence and screenshots, then write the report and prepare the presentation.
4. Do not put names or student IDs in this public repository; add them to the submitted report only.

## Notes for the next person

- bcrypt is **hashing** (one-way), not encryption. Be ready to explain this for requirement 5.4.
- Seeded students all have grades and attendance, so none can be deleted. To demonstrate delete, add a student first.
