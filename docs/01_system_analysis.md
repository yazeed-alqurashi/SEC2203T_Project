# Phase 1 – System Analysis

**Project:** School Data Management and Protection System
**Course:** SEC2203T – Database Administration & Security

## 1.1 Problem and objectives

### Problem statement

A school keeps sensitive information about students, guardians and teachers, together with grades and attendance records. When this information is kept in paper files or separate spreadsheets, it is difficult to search and update, and the same data may be repeated or become inconsistent. It is also hard to control who can see or change it. A user may view records that are not their concern, a grade may be changed after it has been approved, and there may be no record of who made a change. Data may also be lost if there is no backup.

The school therefore needs one database system that organizes its records, gives each user access only to what their role requires, protects sensitive data, records important changes and can be restored after a failure.

The system is designed for a primary school (grades 1 to 6). All data used in the project is synthetic.

### Objectives

1. Store school records in one relational database with keys and constraints that keep the data consistent.
2. Provide a web interface to add, update, delete and search records.
3. Authenticate users and control access according to four roles, in both the application and the database.
4. Protect sensitive data by hashing passwords and encrypting national ID numbers.
5. Prevent finalized grades from being changed by application users.
6. Record data changes and login attempts.
7. Back up the database and recover it after data loss.

## 1.2 Target users and system scope

### Target users

| User | Description | Main tasks in the system |
|---|---|---|
| Administrator | Manages the system for the school | View all records; manage students, guardians and users; record attendance; finalize grades; review the logs |
| Registrar | Handles student registration | View all students; add and update students and guardians; record attendance |
| Teacher | Teaches assigned classes and subjects | View own classes; record their attendance; add and edit grades for own class and subject |
| Guardian | Parent or guardian of one or more students | View own children, their grades and attendance |

The **database administrator** is not a role in the web application. This person sets up the database, runs backup and recovery, and can correct a finalized grade.

### System scope

**In scope**

- Login and logout for the four roles.
- A dashboard with basic figures.
- Student management: view, search, add, update and delete.
- Guardian management: view, search, add, update and delete.
- Viewing, searching, adding and editing grades, and finalizing them.
- Recording, viewing and searching attendance.
- User management: create accounts, edit, reset passwords, unlock and deactivate.
- Audit log and login log.
- Database accounts, privileges, views, triggers and stored procedures.
- Backup and recovery.

**Outside the current user interface** (inserted by the sample data script)

- Managing classes, subjects, teaching assignments and detailed teacher records.

**Out of scope**

- Fees and payments, timetables, messaging and a mobile application.
- Deployment on the internet. The system is a local prototype.

## 1.3 Requirements

### Functional requirements

| ID | The system must... | Users |
|---|---|---|
| FR1 | allow a user to log in with a username and password, and to log out | All |
| FR2 | lock an account for 15 minutes after 5 failed login attempts | All |
| FR3 | show a dashboard with the number of active students and the attendance rate (teachers: own classes) | Administrator, Registrar, Teacher |
| FR4 | show the number of audit entries and failed logins on the dashboard | Administrator |
| FR5 | list students: all students, own classes (teacher) or own children (guardian) | All |
| FR6 | search students by name or class within the permitted records | All |
| FR7 | add a student with class, guardian and national ID | Administrator, Registrar |
| FR8 | update a student's details and status (active, graduated, withdrawn) | Administrator, Registrar |
| FR9 | delete a student after confirmation, only if the student has no grades or attendance records | Administrator |
| FR10 | show and search grades within the permitted records | Administrator, Teacher, Guardian |
| FR11 | allow a teacher to edit a grade of their own class and subject, if it is not finalized and not above the subject maximum | Teacher |
| FR12 | allow all grades of a class and term to be finalized after confirmation | Administrator |
| FR13 | show and search attendance summaries within the permitted records | All |
| FR14 | record changes to students, guardians, grades, attendance and user accounts, with the database account, time and, where available, the web user | System |
| FR15 | record every login attempt | System |
| FR16 | show the audit log and the login log | Administrator |
| FR17 | create a backup of the database and restore it from a backup | Database administrator |
| FR18 | add, update and search guardians, and delete a guardian who has no students | Administrator, Registrar (delete: Administrator) |
| FR19 | allow a teacher to add a first or second term grade for a student of their own class and subject | Teacher |
| FR20 | record and correct daily attendance for a class (teachers: own classes only) | Administrator, Registrar, Teacher |
| FR21 | create, search, edit, unlock, deactivate and reset the password of user accounts | Administrator |

### Non-functional requirements

| ID | Category | Requirement |
|---|---|---|
| NFR1 | Security | Passwords are stored only as salted bcrypt hashes. |
| NFR2 | Security | Each role connects with its own database account that has only the privileges it needs. |
| NFR3 | Security | User input is sent as query parameters; forms are protected against CSRF; sessions expire after 30 minutes without use and end at logout or password reset; repeated failed logins are limited. |
| NFR4 | Security | Passwords and secret keys are kept outside the source code. |
| NFR5 | Privacy | National ID numbers are encrypted with AES-256-GCM in the application and shown only in masked form. Teachers and guardians see only records related to them in the application. |
| NFR6 | Integrity | Primary keys, foreign keys, unique and check constraints and triggers prevent invalid data. |
| NFR7 | Performance | Long lists are shown in pages of 100 rows, and indexes are defined on frequently searched columns. |
| NFR8 | Usability | The interface is in Arabic (right to left), shows clear messages and asks for confirmation before deleting. |
| NFR9 | Reliability | The database can be recovered from a backup, and an incomplete backup file is rejected. |
| NFR10 | Portability | The system uses Python and MariaDB or MySQL. It has been tested with MariaDB on Windows; macOS and MySQL have not been tested yet. |
| NFR11 | Maintainability | The database is created by numbered scripts, and the main security rules have automated tests. |

No response-time or load measurements have been carried out.
