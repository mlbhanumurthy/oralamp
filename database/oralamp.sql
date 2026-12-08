-- ORALAMP database schema (MySQL 5.7+ / MariaDB 10.3+, InnoDB, utf8mb4)
-- Import in phpMyAdmin (WAMP) or: mysql -u root -p < database/oralamp.sql

CREATE DATABASE IF NOT EXISTS oralamp CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE oralamp;

CREATE TABLE IF NOT EXISTS users (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(190) NOT NULL UNIQUE,
    mobile CHAR(10) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    language VARCHAR(5) NOT NULL DEFAULT 'en',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS screenings (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    lesion_duration VARCHAR(16) NOT NULL,
    habits VARCHAR(255) NOT NULL DEFAULT '',
    priority VARCHAR(16) NOT NULL,
    any_model_flag TINYINT(1) NOT NULL DEFAULT 0,
    classifier_threshold DECIMAL(6,4) NOT NULL,
    gate_threshold DECIMAL(6,4) NOT NULL,
    model_name VARCHAR(120) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_screenings_user (user_id, created_at),
    CONSTRAINT fk_screenings_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS screening_views (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    screening_id INT UNSIGNED NOT NULL,
    view_key VARCHAR(32) NOT NULL,
    image_path VARCHAR(255) NOT NULL,
    similarity DECIMAL(6,4) NOT NULL,
    classifier_score DECIMAL(6,4) NOT NULL,
    model_flag TINYINT(1) NOT NULL,
    UNIQUE KEY uq_screening_view (screening_id, view_key),
    CONSTRAINT fk_views_screening FOREIGN KEY (screening_id) REFERENCES screenings(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Only rows with verified = 1 are ever shown to users. Add providers with
-- `python manage.py add-specialist` after checking them against an official register.
CREATE TABLE IF NOT EXISTS specialists (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    specialty VARCHAR(120) NOT NULL,
    facility VARCHAR(200) NOT NULL,
    address VARCHAR(255) NOT NULL,
    city VARCHAR(100) NOT NULL,
    phone VARCHAR(30) NULL,
    latitude DECIMAL(9,6) NOT NULL,
    longitude DECIMAL(9,6) NOT NULL,
    verified TINYINT(1) NOT NULL DEFAULT 0,
    verification_source VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_specialists_verified (verified)
) ENGINE=InnoDB;
