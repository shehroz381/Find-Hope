-- =====================================================================
-- Missing Person Identification and Tracking System Using AI and CCTV
-- Centralized MySQL Database Schema
-- Database Name: missing_person_tracking
-- Compatibility: MySQL 5.7+ / MySQL 8.0+ / MariaDB 10.4+ (XAMPP / phpMyAdmin)
-- =====================================================================

CREATE DATABASE IF NOT EXISTS `missing_person_tracking`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `missing_person_tracking`;

-- ---------------------------------------------------------------------
-- 1. Table: users
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `users` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `full_name` VARCHAR(150) NOT NULL,
  `email` VARCHAR(150) NOT NULL UNIQUE,
  `phone` VARCHAR(30) NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `address` TEXT NULL,
  `role` ENUM('user', 'police', 'admin') NOT NULL DEFAULT 'user',
  `is_active` BOOLEAN NOT NULL DEFAULT TRUE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX `idx_users_email` (`email`),
  INDEX `idx_users_role` (`role`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 2. Table: police_departments
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `police_departments` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(150) NOT NULL,
  `department_code` VARCHAR(50) NOT NULL UNIQUE,
  `city` VARCHAR(100) NOT NULL,
  `state` VARCHAR(100) NULL,
  `contact_number` VARCHAR(50) NULL,
  `emergency_helpline` VARCHAR(50) NULL,
  `address` TEXT NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 3. Table: police_officers
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `police_officers` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `user_id` INT NOT NULL UNIQUE,
  `badge_number` VARCHAR(50) NOT NULL UNIQUE,
  `rank` VARCHAR(80) NOT NULL,
  `department_id` INT NULL,
  `station_name` VARCHAR(150) NULL,
  `is_verified` BOOLEAN NOT NULL DEFAULT TRUE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_police_officer_user` FOREIGN KEY (`user_id`)
    REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_police_officer_dept` FOREIGN KEY (`department_id`)
    REFERENCES `police_departments` (`id`) ON DELETE SET NULL,
  INDEX `idx_officer_badge` (`badge_number`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 4. Table: missing_persons
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `missing_persons` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `case_number` VARCHAR(50) NOT NULL UNIQUE,
  `reporter_id` INT NOT NULL,
  `full_name` VARCHAR(150) NOT NULL,
  `age` INT NOT NULL,
  `gender` ENUM('Male', 'Female', 'Other') NOT NULL,
  `height` VARCHAR(50) NULL,
  `weight` VARCHAR(50) NULL,
  `blood_group` VARCHAR(10) NULL,
  `physical_appearance` TEXT NULL,
  `identification_marks` TEXT NULL,
  `last_seen_location` VARCHAR(255) NOT NULL,
  `last_seen_date` DATE NOT NULL,
  `last_seen_time` TIME NULL,
  `clothing_description` TEXT NULL,
  `additional_information` TEXT NULL,
  `relationship` VARCHAR(100) NULL,
  `primary_photo` VARCHAR(255) NULL,
  `status` ENUM('Pending', 'Approved', 'Active', 'Under Investigation', 'Found', 'Closed', 'Rejected') NOT NULL DEFAULT 'Pending',
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT `fk_mp_reporter` FOREIGN KEY (`reporter_id`)
    REFERENCES `users` (`id`) ON DELETE RESTRICT,
  INDEX `idx_mp_case_number` (`case_number`),
  INDEX `idx_mp_status` (`status`),
  INDEX `idx_mp_location` (`last_seen_location`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 5. Table: missing_person_images
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `missing_person_images` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `missing_person_id` INT NOT NULL,
  `image_path` VARCHAR(255) NOT NULL,
  `image_type` VARCHAR(50) NOT NULL DEFAULT 'profile',
  `is_primary` BOOLEAN NOT NULL DEFAULT FALSE,
  `uploaded_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_mpi_missing_person` FOREIGN KEY (`missing_person_id`)
    REFERENCES `missing_persons` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 6. Table: cases
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `cases` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `case_number` VARCHAR(50) NOT NULL UNIQUE,
  `missing_person_id` INT NOT NULL UNIQUE,
  `priority` ENUM('Low', 'Medium', 'High', 'Critical') NOT NULL DEFAULT 'High',
  `status` ENUM('Pending', 'Active', 'Under Investigation', 'Resolved', 'Closed', 'Rejected') NOT NULL DEFAULT 'Pending',
  `lead_officer_id` INT NULL,
  `resolution_summary` TEXT NULL,
  `resolved_at` DATETIME NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT `fk_cases_missing_person` FOREIGN KEY (`missing_person_id`)
    REFERENCES `missing_persons` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_cases_lead_officer` FOREIGN KEY (`lead_officer_id`)
    REFERENCES `police_officers` (`id`) ON DELETE SET NULL,
  INDEX `idx_cases_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 7. Table: case_assignments
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `case_assignments` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `case_id` INT NOT NULL,
  `officer_id` INT NOT NULL,
  `assigned_by` INT NULL,
  `role_in_case` VARCHAR(100) NOT NULL DEFAULT 'Investigating Officer',
  `assigned_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_ca_case` FOREIGN KEY (`case_id`)
    REFERENCES `cases` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_ca_officer` FOREIGN KEY (`officer_id`)
    REFERENCES `police_officers` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_ca_assigner` FOREIGN KEY (`assigned_by`)
    REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 8. Table: case_updates
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `case_updates` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `case_id` INT NOT NULL,
  `updated_by` INT NOT NULL,
  `title` VARCHAR(200) NOT NULL,
  `description` TEXT NOT NULL,
  `is_public` BOOLEAN NOT NULL DEFAULT TRUE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_cu_case` FOREIGN KEY (`case_id`)
    REFERENCES `cases` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_cu_user` FOREIGN KEY (`updated_by`)
    REFERENCES `users` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 9. Table: face_embeddings
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `face_embeddings` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `missing_person_id` INT NULL,
  `image_id` INT NULL,
  `source_type` ENUM('missing_person', 'found_person', 'cctv_frame') NOT NULL DEFAULT 'missing_person',
  `model_name` VARCHAR(100) NOT NULL DEFAULT 'Facenet512',
  `embedding_json` LONGTEXT NOT NULL,
  `embedding_dim` INT NOT NULL DEFAULT 512,
  `face_confidence` FLOAT NOT NULL DEFAULT 1.0,
  `bounding_box` VARCHAR(100) NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_fe_missing_person` FOREIGN KEY (`missing_person_id`)
    REFERENCES `missing_persons` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_fe_image` FOREIGN KEY (`image_id`)
    REFERENCES `missing_person_images` (`id`) ON DELETE SET NULL,
  INDEX `idx_fe_source_type` (`source_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 10. Table: cctv_cameras
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `cctv_cameras` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `camera_code` VARCHAR(50) NOT NULL UNIQUE,
  `camera_name` VARCHAR(150) NOT NULL,
  `location_name` VARCHAR(255) NOT NULL,
  `latitude` DECIMAL(10, 8) NULL,
  `longitude` DECIMAL(11, 8) NULL,
  `rtsp_url` VARCHAR(500) NULL,
  `is_active` BOOLEAN NOT NULL DEFAULT TRUE,
  `status` ENUM('Online', 'Offline', 'Monitoring', 'Error') NOT NULL DEFAULT 'Online',
  `fps` INT NOT NULL DEFAULT 25,
  `resolution` VARCHAR(50) NOT NULL DEFAULT '1920x1080',
  `department_id` INT NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_cctv_dept` FOREIGN KEY (`department_id`)
    REFERENCES `police_departments` (`id`) ON DELETE SET NULL,
  INDEX `idx_cctv_code` (`camera_code`),
  INDEX `idx_cctv_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 11. Table: cctv_detections
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `cctv_detections` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `camera_id` INT NULL,
  `video_source_type` ENUM('Live_RTSP', 'Recorded_Video', 'Direct_Upload') NOT NULL DEFAULT 'Recorded_Video',
  `frame_path` VARCHAR(255) NOT NULL,
  `crop_face_path` VARCHAR(255) NOT NULL,
  `detection_timestamp` DATETIME DEFAULT CURRENT_TIMESTAMP,
  `location` VARCHAR(255) NOT NULL,
  `detected_faces_count` INT NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_det_camera` FOREIGN KEY (`camera_id`)
    REFERENCES `cctv_cameras` (`id`) ON DELETE SET NULL,
  INDEX `idx_det_time` (`detection_timestamp`),
  INDEX `idx_det_location` (`location`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 12. Table: ai_match_results
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `ai_match_results` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `detection_id` INT NULL,
  `missing_person_id` INT NOT NULL,
  `case_id` INT NULL,
  `similarity_score` FLOAT NOT NULL,
  `distance_metric` VARCHAR(50) NOT NULL DEFAULT 'cosine',
  `distance_value` FLOAT NOT NULL,
  `verification_status` ENUM('Possible Match', 'Under Police Verification', 'Verified Match', 'Rejected Match') NOT NULL DEFAULT 'Possible Match',
  `verified_by` INT NULL,
  `verification_notes` TEXT NULL,
  `verified_at` DATETIME NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_match_detection` FOREIGN KEY (`detection_id`)
    REFERENCES `cctv_detections` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_match_mp` FOREIGN KEY (`missing_person_id`)
    REFERENCES `missing_persons` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_match_case` FOREIGN KEY (`case_id`)
    REFERENCES `cases` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_match_verifier` FOREIGN KEY (`verified_by`)
    REFERENCES `police_officers` (`id`) ON DELETE SET NULL,
  INDEX `idx_match_status` (`verification_status`),
  INDEX `idx_match_score` (`similarity_score`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 13. Table: notifications
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `notifications` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `user_id` INT NOT NULL,
  `title` VARCHAR(200) NOT NULL,
  `message` TEXT NOT NULL,
  `type` ENUM('alert', 'case_update', 'status_change', 'system', 'match_found') NOT NULL DEFAULT 'system',
  `link_url` VARCHAR(255) NULL,
  `is_read` BOOLEAN NOT NULL DEFAULT FALSE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_notif_user` FOREIGN KEY (`user_id`)
    REFERENCES `users` (`id`) ON DELETE CASCADE,
  INDEX `idx_notif_user` (`user_id`, `is_read`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 14. Table: investigation_notes
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `investigation_notes` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `case_id` INT NOT NULL,
  `officer_id` INT NOT NULL,
  `note_title` VARCHAR(200) NOT NULL,
  `note_content` TEXT NOT NULL,
  `is_confidential` BOOLEAN NOT NULL DEFAULT FALSE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_in_case` FOREIGN KEY (`case_id`)
    REFERENCES `cases` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_in_officer` FOREIGN KEY (`officer_id`)
    REFERENCES `police_officers` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 15. Table: activity_logs
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `activity_logs` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `user_id` INT NULL,
  `action` VARCHAR(150) NOT NULL,
  `entity_type` VARCHAR(80) NULL,
  `entity_id` INT NULL,
  `details` TEXT NULL,
  `ip_address` VARCHAR(50) NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT `fk_act_user` FOREIGN KEY (`user_id`)
    REFERENCES `users` (`id`) ON DELETE SET NULL,
  INDEX `idx_act_user` (`user_id`),
  INDEX `idx_act_action` (`action`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
