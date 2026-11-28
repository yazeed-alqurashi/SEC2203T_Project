-- =====================================================================
-- SEC2203T - School Data Management & Protection System
-- Phase 3: Database Implementation (MySQL / MariaDB)
-- =====================================================================
DROP DATABASE IF EXISTS school_db;
CREATE DATABASE school_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE school_db;

-- ---------- Users & Roles (Security) ----------
CREATE TABLE roles (
    role_id     TINYINT PRIMARY KEY AUTO_INCREMENT,
    role_name   VARCHAR(30) NOT NULL UNIQUE      -- admin, teacher, registrar, guardian
);

CREATE TABLE users (
    user_id         INT PRIMARY KEY AUTO_INCREMENT,
    username        VARCHAR(50)  NOT NULL UNIQUE,
    password_hash   VARCHAR(100) NOT NULL,        -- bcrypt hash, never plain text
    role_id         TINYINT      NOT NULL,
    full_name       VARCHAR(100) NOT NULL,
    failed_attempts TINYINT      NOT NULL DEFAULT 0,
    locked_until    DATETIME     NULL,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    session_version INT          NOT NULL DEFAULT 0,  -- raised on logout/password reset to end sessions
    created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_users_role FOREIGN KEY (role_id) REFERENCES roles(role_id)
);

-- ---------- Core academic entities ----------
CREATE TABLE classes (
    class_id    INT PRIMARY KEY AUTO_INCREMENT,
    class_name  VARCHAR(50) NOT NULL,             -- e.g. "Grade 5 - A"
    grade_level TINYINT     NOT NULL CHECK (grade_level BETWEEN 1 AND 12),
    academic_year VARCHAR(9) NOT NULL,            -- e.g. 2026-2027
    UNIQUE (class_name, academic_year)
);

CREATE TABLE subjects (
    subject_id   INT PRIMARY KEY AUTO_INCREMENT,
    subject_name VARCHAR(80) NOT NULL UNIQUE,
    max_grade    DECIMAL(5,2) NOT NULL DEFAULT 100
);

CREATE TABLE teachers (
    teacher_id INT PRIMARY KEY AUTO_INCREMENT,
    user_id    INT UNIQUE NULL,
    full_name  VARCHAR(100) NOT NULL,
    national_id_enc VARBINARY(255) NULL,          -- AES-256-GCM, encrypted by the application
    phone      VARCHAR(20) NULL,
    email      VARCHAR(100) NULL UNIQUE,
    hire_date  DATE NOT NULL,
    CONSTRAINT fk_teachers_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE guardians (
    guardian_id INT PRIMARY KEY AUTO_INCREMENT,
    user_id     INT UNIQUE NULL,
    full_name   VARCHAR(100) NOT NULL,
    phone       VARCHAR(20)  NOT NULL,
    national_id_enc VARBINARY(255) NULL,          -- AES-256-GCM, encrypted by the application
    email       VARCHAR(100) NULL,
    CONSTRAINT fk_guardians_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE students (
    student_id  INT PRIMARY KEY AUTO_INCREMENT,
    full_name   VARCHAR(100) NOT NULL,
    birth_date  DATE NOT NULL,
    gender      ENUM('M','F') NOT NULL,
    national_id_enc VARBINARY(255) NULL,          -- AES-256-GCM, encrypted by the application
    class_id    INT NOT NULL,
    guardian_id INT NOT NULL,
    enrolled_on DATE NOT NULL DEFAULT (CURRENT_DATE),
    status      ENUM('active','graduated','withdrawn') NOT NULL DEFAULT 'active',
    CONSTRAINT fk_students_class    FOREIGN KEY (class_id)    REFERENCES classes(class_id),
    CONSTRAINT fk_students_guardian FOREIGN KEY (guardian_id) REFERENCES guardians(guardian_id)
);

-- Teacher <-> Class <-> Subject (resolves M:N)
CREATE TABLE teaching_assignments (
    assignment_id INT PRIMARY KEY AUTO_INCREMENT,
    teacher_id    INT NOT NULL,
    class_id      INT NOT NULL,
    subject_id    INT NOT NULL,
    UNIQUE (teacher_id, class_id, subject_id),
    CONSTRAINT fk_ta_teacher FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    CONSTRAINT fk_ta_class   FOREIGN KEY (class_id)   REFERENCES classes(class_id)    ON DELETE CASCADE,
    CONSTRAINT fk_ta_subject FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
);

CREATE TABLE grades (
    grade_id   INT PRIMARY KEY AUTO_INCREMENT,
    student_id INT NOT NULL,
    subject_id INT NOT NULL,
    term       TINYINT NOT NULL CHECK (term IN (1,2)),
    score      DECIMAL(5,2) NOT NULL CHECK (score >= 0),
    is_final   BOOLEAN NOT NULL DEFAULT FALSE,    -- locked after approval
    entered_by INT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE (student_id, subject_id, term),
    -- RESTRICT: a student who has grades or attendance cannot be deleted (set status to 'withdrawn')
    CONSTRAINT fk_grades_student FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE RESTRICT,
    CONSTRAINT fk_grades_subject FOREIGN KEY (subject_id) REFERENCES subjects(subject_id),
    CONSTRAINT fk_grades_user    FOREIGN KEY (entered_by) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE attendance (
    attendance_id INT PRIMARY KEY AUTO_INCREMENT,
    student_id    INT NOT NULL,
    att_date      DATE NOT NULL,
    status        ENUM('present','absent','late','excused') NOT NULL,
    note          VARCHAR(200) NULL,
    UNIQUE (student_id, att_date),
    CONSTRAINT fk_att_student FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE RESTRICT
);

-- ---------- Audit ----------
CREATE TABLE audit_log (
    log_id      BIGINT PRIMARY KEY AUTO_INCREMENT,
    table_name  VARCHAR(50) NOT NULL,
    record_id   INT NOT NULL,
    action      ENUM('INSERT','UPDATE','DELETE') NOT NULL,
    old_value   VARCHAR(255) NULL,
    new_value   VARCHAR(255) NULL,
    db_user     VARCHAR(100) NOT NULL,
    app_user_id INT NULL,
    changed_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE login_log (
    login_id   BIGINT PRIMARY KEY AUTO_INCREMENT,
    username   VARCHAR(50) NOT NULL,
    success    BOOLEAN NOT NULL,
    ip_address VARCHAR(45) NULL,
    attempted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_students_name   ON students(full_name);
CREATE INDEX idx_students_class  ON students(class_id);
CREATE INDEX idx_att_date        ON attendance(att_date);
CREATE INDEX idx_grades_student  ON grades(student_id);
CREATE INDEX idx_audit_table     ON audit_log(table_name, record_id);
