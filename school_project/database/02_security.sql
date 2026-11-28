-- =====================================================================
-- Phase 5: Security Implementation
-- Triggers (audit + lock), Views (masking), Procedures, DB roles/users
-- Run as MySQL root AFTER 01_schema.sql
-- =====================================================================
USE school_db;

-- ---------- Seed roles ----------
INSERT INTO roles (role_name) VALUES ('admin'),('teacher'),('registrar'),('guardian');

-- ---------- Triggers ----------
DELIMITER //

-- Audit triggers record db_user = USER(), the database account that is connected.
-- (CURRENT_USER() inside a trigger would only return the trigger's creator.)
-- app_user_id is the web user, set by the application and by sp_set_grade.

-- Audit grade changes and finalization
CREATE TRIGGER trg_grades_audit_update
AFTER UPDATE ON grades FOR EACH ROW
BEGIN
    IF NOT (OLD.score <=> NEW.score AND OLD.is_final <=> NEW.is_final AND OLD.term <=> NEW.term
            AND OLD.student_id <=> NEW.student_id AND OLD.subject_id <=> NEW.subject_id) THEN
        INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
        VALUES ('grades', NEW.grade_id, 'UPDATE',
                CONCAT('score=', OLD.score, ',final=', OLD.is_final, ',student=', OLD.student_id, ',subject=', OLD.subject_id, ',term=', OLD.term),
                CONCAT('score=', NEW.score, ',final=', NEW.is_final, ',student=', NEW.student_id, ',subject=', NEW.subject_id, ',term=', NEW.term),
                USER(), @app_user_id);
    END IF;
END//

CREATE TRIGGER trg_grades_audit_insert
AFTER INSERT ON grades FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
    VALUES ('grades', NEW.grade_id, 'INSERT', NULL, CONCAT('score=', NEW.score), USER(), @app_user_id);
END//

CREATE TRIGGER trg_grades_audit_delete
AFTER DELETE ON grades FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
    VALUES ('grades', OLD.grade_id, 'DELETE',
            CONCAT('score=', OLD.score, ',student=', OLD.student_id, ',subject=', OLD.subject_id, ',term=', OLD.term),
            NULL, USER(), @app_user_id);
END//

-- A finalized grade cannot be changed, unlocked or deleted. Only the database
-- administrator (root) may correct one, and the change is still audited.
CREATE TRIGGER trg_grades_lock
BEFORE UPDATE ON grades FOR EACH ROW
BEGIN
    IF OLD.is_final = TRUE AND USER() NOT LIKE 'root@%'
       AND NOT (NEW.score <=> OLD.score AND NEW.is_final <=> OLD.is_final
                AND NEW.student_id <=> OLD.student_id AND NEW.subject_id <=> OLD.subject_id
                AND NEW.term <=> OLD.term AND NEW.entered_by <=> OLD.entered_by) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Grade is finalized and cannot be modified';
    END IF;
END//

CREATE TRIGGER trg_grades_lock_delete
BEFORE DELETE ON grades FOR EACH ROW
BEGIN
    IF OLD.is_final = TRUE AND USER() NOT LIKE 'root@%' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Grade is finalized and cannot be deleted';
    END IF;
END//

-- Prevent score above subject max
CREATE TRIGGER trg_grades_max_ins
BEFORE INSERT ON grades FOR EACH ROW
BEGIN
    DECLARE m DECIMAL(5,2);
    SELECT max_grade INTO m FROM subjects WHERE subject_id = NEW.subject_id;
    IF NEW.score > m THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Score exceeds subject maximum';
    END IF;
END//

CREATE TRIGGER trg_grades_max_upd
BEFORE UPDATE ON grades FOR EACH ROW
BEGIN
    DECLARE m DECIMAL(5,2);
    SELECT max_grade INTO m FROM subjects WHERE subject_id = NEW.subject_id;
    IF NEW.score > m THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Score exceeds subject maximum';
    END IF;
END//

-- Audit students: add, change, delete (national ID is never written to the log)
CREATE TRIGGER trg_students_audit_insert
AFTER INSERT ON students FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
    VALUES ('students', NEW.student_id, 'INSERT', NULL,
            CONCAT('name=', NEW.full_name, ',class=', NEW.class_id, ',guardian=', NEW.guardian_id),
            USER(), @app_user_id);
END//

CREATE TRIGGER trg_students_audit_delete
AFTER DELETE ON students FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
    VALUES ('students', OLD.student_id, 'DELETE', OLD.full_name, NULL, USER(), @app_user_id);
END//

CREATE TRIGGER trg_students_audit_update
AFTER UPDATE ON students FOR EACH ROW
BEGIN
    DECLARE before_v, after_v VARCHAR(255);
    SET before_v = CONCAT('name=', OLD.full_name, ',birth=', OLD.birth_date, ',gender=', OLD.gender,
                          ',class=', OLD.class_id, ',guardian=', OLD.guardian_id, ',status=', OLD.status);
    SET after_v  = CONCAT('name=', NEW.full_name, ',birth=', NEW.birth_date, ',gender=', NEW.gender,
                          ',class=', NEW.class_id, ',guardian=', NEW.guardian_id, ',status=', NEW.status);
    IF BINARY before_v <> BINARY after_v OR NOT (OLD.national_id_enc <=> NEW.national_id_enc) THEN
        INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
        VALUES ('students', NEW.student_id, 'UPDATE', before_v, after_v, USER(), @app_user_id);
    END IF;
END//

-- Audit user accounts: role, active state, password change (never the hash itself).
-- Failed login counters are not logged here; every attempt is in login_log.
CREATE TRIGGER trg_users_audit_insert
AFTER INSERT ON users FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
    VALUES ('users', NEW.user_id, 'INSERT', NULL,
            CONCAT('username=', NEW.username, ',role=', NEW.role_id), USER(), @app_user_id);
END//

CREATE TRIGGER trg_users_audit_update
AFTER UPDATE ON users FOR EACH ROW
BEGIN
    IF NOT (OLD.username <=> NEW.username AND OLD.role_id <=> NEW.role_id
            AND OLD.is_active <=> NEW.is_active AND OLD.password_hash <=> NEW.password_hash) THEN
        INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
        VALUES ('users', NEW.user_id, 'UPDATE',
                CONCAT('username=', OLD.username, ',role=', OLD.role_id, ',active=', OLD.is_active),
                CONCAT('username=', NEW.username, ',role=', NEW.role_id, ',active=', NEW.is_active,
                       IF(OLD.password_hash <=> NEW.password_hash, '', ',password changed')),
                USER(), @app_user_id);
    END IF;
END//

-- Audit guardians and attendance. Bulk inserts by the seed script (root) are not logged.
CREATE TRIGGER trg_guardians_audit_insert
AFTER INSERT ON guardians FOR EACH ROW
BEGIN
    IF USER() NOT LIKE 'root@%' THEN
        INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
        VALUES ('guardians', NEW.guardian_id, 'INSERT', NULL, CONCAT('name=', NEW.full_name), USER(), @app_user_id);
    END IF;
END//

CREATE TRIGGER trg_guardians_audit_update
AFTER UPDATE ON guardians FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
    VALUES ('guardians', NEW.guardian_id, 'UPDATE',
            LEFT(CONCAT_WS(',', OLD.full_name, OLD.phone, OLD.email), 255),
            LEFT(CONCAT_WS(',', NEW.full_name, NEW.phone, NEW.email), 255), USER(), @app_user_id);
END//

CREATE TRIGGER trg_guardians_audit_delete
AFTER DELETE ON guardians FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
    VALUES ('guardians', OLD.guardian_id, 'DELETE', OLD.full_name, NULL, USER(), @app_user_id);
END//

CREATE TRIGGER trg_attendance_audit_insert
AFTER INSERT ON attendance FOR EACH ROW
BEGIN
    IF USER() NOT LIKE 'root@%' THEN
        INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
        VALUES ('attendance', NEW.attendance_id, 'INSERT', NULL,
                CONCAT('student=', NEW.student_id, ',date=', NEW.att_date, ',status=', NEW.status), USER(), @app_user_id);
    END IF;
END//

CREATE TRIGGER trg_attendance_audit_update
AFTER UPDATE ON attendance FOR EACH ROW
BEGIN
    IF NOT (OLD.status <=> NEW.status AND OLD.note <=> NEW.note) THEN
        INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
        VALUES ('attendance', NEW.attendance_id, 'UPDATE',
                LEFT(CONCAT_WS(',', OLD.status, OLD.note), 255), LEFT(CONCAT_WS(',', NEW.status, NEW.note), 255),
                USER(), @app_user_id);
    END IF;
END//

CREATE TRIGGER trg_attendance_audit_delete
AFTER DELETE ON attendance FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, db_user, app_user_id)
    VALUES ('attendance', OLD.attendance_id, 'DELETE',
            CONCAT('student=', OLD.student_id, ',date=', OLD.att_date, ',status=', OLD.status), NULL, USER(), @app_user_id);
END//

-- ---------- Stored procedures ----------
-- Safe grade entry / update (single transaction, parameterized)
CREATE PROCEDURE sp_set_grade(
    IN p_student INT, IN p_subject INT, IN p_term TINYINT,
    IN p_score DECIMAL(5,2), IN p_user INT)
BEGIN
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN ROLLBACK; RESIGNAL; END;
    -- p_user must be a teacher assigned to this student's class and this subject
    IF NOT EXISTS (SELECT 1 FROM teachers t
                   JOIN teaching_assignments a ON a.teacher_id = t.teacher_id
                   JOIN students s ON s.class_id = a.class_id
                   WHERE t.user_id = p_user AND s.student_id = p_student AND a.subject_id = p_subject) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Teacher is not assigned to this class and subject';
    END IF;
    START TRANSACTION;
    SET @app_user_id = p_user;
    INSERT INTO grades(student_id, subject_id, term, score, entered_by)
    VALUES (p_student, p_subject, p_term, p_score, p_user)
    ON DUPLICATE KEY UPDATE score = VALUES(score), entered_by = VALUES(entered_by);
    COMMIT;
END//

-- Record or correct one student's attendance. Teachers: only students of their own classes.
CREATE PROCEDURE sp_set_attendance(
    IN p_student INT, IN p_date DATE, IN p_status VARCHAR(10), IN p_note VARCHAR(200), IN p_user INT)
BEGIN
    IF p_status NOT IN ('present','absent','late','excused') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Invalid attendance status';
    END IF;
    IF p_date > CURRENT_DATE THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Attendance date is in the future';
    END IF;
    IF USER() LIKE 'school_teacher@%' AND NOT EXISTS (
           SELECT 1 FROM teachers t
           JOIN teaching_assignments a ON a.teacher_id = t.teacher_id
           JOIN students s ON s.class_id = a.class_id
           WHERE t.user_id = p_user AND s.student_id = p_student) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Teacher is not assigned to this class';
    END IF;
    SET @app_user_id = p_user;
    INSERT INTO attendance(student_id, att_date, status, note)
    VALUES (p_student, p_date, p_status, p_note)
    ON DUPLICATE KEY UPDATE status = VALUES(status), note = VALUES(note);
END//

-- Finalize all grades of a class for a term
CREATE PROCEDURE sp_finalize_term(IN p_class INT, IN p_term TINYINT)
BEGIN
    UPDATE grades g JOIN students s ON s.student_id = g.student_id
       SET g.is_final = TRUE
     WHERE s.class_id = p_class AND g.term = p_term;
END//

DELIMITER ;

-- ---------- Views (least privilege + masking) ----------
-- Registrar sees students with masked national ID is NOT exposed at all
CREATE VIEW v_students_public AS
SELECT s.student_id, s.full_name, s.birth_date, s.gender, s.class_id, c.class_name, s.status, s.guardian_id
FROM students s JOIN classes c ON c.class_id = s.class_id;

CREATE VIEW v_attendance_summary AS
SELECT s.student_id, s.full_name, c.class_name,
       SUM(a.status='present') AS present_days,
       SUM(a.status='absent')  AS absent_days,
       SUM(a.status='late')    AS late_days,
       SUM(a.status='excused') AS excused_days
FROM students s
JOIN classes c ON c.class_id = s.class_id
LEFT JOIN attendance a ON a.student_id = s.student_id
GROUP BY s.student_id, s.full_name, c.class_name;

CREATE VIEW v_attendance_daily AS
SELECT a.student_id, s.class_id, a.att_date, a.status, a.note
FROM attendance a JOIN students s ON s.student_id = a.student_id;

CREATE VIEW v_grades_report AS
SELECT g.grade_id, s.student_id, s.full_name, sub.subject_name, g.term, g.score, g.is_final, s.class_id, g.subject_id
FROM grades g
JOIN students s   ON s.student_id = g.student_id
JOIN subjects sub ON sub.subject_id = g.subject_id;

-- ---------- Database accounts & privileges (RBAC at DB level) ----------
-- The accounts are created by 00_accounts.py (passwords come from .env).
-- This part only grants privileges to them.

-- Least privilege: each account gets only what its screens need.
-- Admin: manages school records. Grades change only through procedures, logs are read-only,
-- and it cannot alter or drop tables, views or triggers.
GRANT SELECT, INSERT, UPDATE, DELETE ON school_db.students             TO 'school_admin'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON school_db.guardians            TO 'school_admin'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON school_db.teachers             TO 'school_admin'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON school_db.classes              TO 'school_admin'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON school_db.subjects             TO 'school_admin'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON school_db.teaching_assignments TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.attendance           TO 'school_admin'@'localhost';
GRANT SELECT, INSERT, UPDATE         ON school_db.users                TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.roles                TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.grades               TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.audit_log            TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.login_log            TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.v_students_public    TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.v_grades_report      TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.v_attendance_summary TO 'school_admin'@'localhost';
GRANT SELECT ON school_db.v_attendance_daily   TO 'school_admin'@'localhost';
GRANT EXECUTE ON PROCEDURE school_db.sp_finalize_term TO 'school_admin'@'localhost';
GRANT EXECUTE ON PROCEDURE school_db.sp_set_attendance TO 'school_admin'@'localhost';

-- Registrar: manage students/guardians/attendance, read classes; NO access to grades
GRANT SELECT, INSERT, UPDATE ON school_db.students   TO 'school_registrar'@'localhost';
GRANT SELECT, INSERT, UPDATE ON school_db.guardians  TO 'school_registrar'@'localhost';
GRANT SELECT ON school_db.classes              TO 'school_registrar'@'localhost';
GRANT SELECT ON school_db.v_students_public    TO 'school_registrar'@'localhost';
GRANT SELECT ON school_db.v_attendance_summary TO 'school_registrar'@'localhost';
GRANT SELECT ON school_db.v_attendance_daily   TO 'school_registrar'@'localhost';
GRANT EXECUTE ON PROCEDURE school_db.sp_set_attendance TO 'school_registrar'@'localhost';

-- Teacher: read through views; change grades and attendance ONLY through procedures
GRANT SELECT ON school_db.v_students_public    TO 'school_teacher'@'localhost';
GRANT SELECT ON school_db.v_grades_report      TO 'school_teacher'@'localhost';
GRANT SELECT ON school_db.v_attendance_summary TO 'school_teacher'@'localhost';
GRANT SELECT ON school_db.classes              TO 'school_teacher'@'localhost';
GRANT SELECT ON school_db.subjects             TO 'school_teacher'@'localhost';
GRANT SELECT ON school_db.teaching_assignments TO 'school_teacher'@'localhost';
GRANT SELECT ON school_db.v_attendance_daily   TO 'school_teacher'@'localhost';
GRANT EXECUTE ON PROCEDURE school_db.sp_set_grade TO 'school_teacher'@'localhost';
GRANT EXECUTE ON PROCEDURE school_db.sp_set_attendance TO 'school_teacher'@'localhost';

-- Guardian: read-only views (the application limits rows to the guardian's own children)
GRANT SELECT ON school_db.v_students_public    TO 'school_guardian'@'localhost';
GRANT SELECT ON school_db.v_grades_report      TO 'school_guardian'@'localhost';
GRANT SELECT ON school_db.v_attendance_summary TO 'school_guardian'@'localhost';

-- Auth account: used ONLY for login and session checks
GRANT SELECT ON school_db.users TO 'school_auth'@'localhost';
GRANT SELECT ON school_db.roles TO 'school_auth'@'localhost';
GRANT UPDATE (failed_attempts, locked_until, session_version) ON school_db.users TO 'school_auth'@'localhost';
GRANT SELECT, INSERT ON school_db.login_log TO 'school_auth'@'localhost';
GRANT SELECT (teacher_id, user_id)  ON school_db.teachers  TO 'school_auth'@'localhost';
GRANT SELECT (guardian_id, user_id) ON school_db.guardians TO 'school_auth'@'localhost';

-- Backup account: read-only. The server-wide right needed to read stored procedure
-- definitions differs between MySQL and MariaDB, so 00_accounts.py grants it.
GRANT SELECT, LOCK TABLES, SHOW VIEW, TRIGGER, EVENT ON school_db.* TO 'school_backup'@'localhost';

FLUSH PRIVILEGES;
