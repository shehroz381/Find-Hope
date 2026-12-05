# Missing Person Identification and Tracking System Using AI and CCTV Surveillance

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1.3-000000?style=flat&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![MySQL](https://img.shields.io/badge/MySQL-XAMPP%20Compatible-4479A1?style=flat&logo=mysql&logoColor=white)](https://www.mysql.com/)
[![OpenCV](https://img.shields.io/badge/OpenCV-Computer%20Vision-5C3EE8?style=flat&logo=opencv&logoColor=white)](https://opencv.org/)
[![DeepFace](https://img.shields.io/badge/DeepFace-Facial%20Embeddings-FF6F00?style=flat)](https://github.com/serengil/deepface)
[![Bootstrap](https://img.shields.io/badge/Bootstrap-5.3-7952B3?style=flat&logo=bootstrap&logoColor=white)](https://getbootstrap.com/)

---

## 1. Project Overview

The **Missing Person Identification and Tracking System Using AI and CCTV Surveillance** is an enterprise-grade, intelligent law enforcement and citizen assistance web application. It bridges the critical response gap during missing person emergencies by combining **Artificial Intelligence (DeepFace / OpenCV facial embeddings)** with **live RTSP CCTV streams and recorded video footage analysis**.

### Key Objectives
- **Centralized Dossier Management**: Allows citizens to submit high-resolution missing person reports with automated facial feature extraction.
- **Automated CCTV Surveillance**: Scans recorded video footage and live RTSP camera feeds, detecting human faces and comparing them against registered missing person biometric vectors.
- **Mandatory Human-in-the-Loop Verification**: Possible matches generate real-time priority alerts for authorized police officers. Officers must review side-by-side portrait comparisons before officially confirming an identification.
- **Full Case Transparency**: Citizens track live investigation updates, status milestones, and police-verified sightings.
- **Auditing & Analytics**: Administrators monitor system activity logs, officer performance, regional hotspots, and CCTV network health.

---

## 2. System Architecture

```
missing_person_tracking/
│
├── app/
│   ├── __init__.py               # Flask Application Factory & Blueprints
│   ├── config.py                 # Multi-environment & DB configuration
│   ├── models/                   # 15 Normalized Database Entities
│   │   ├── __init__.py
│   │   ├── user.py               # Users (Citizen, Police, Admin)
│   │   ├── police.py             # Police Officers & Departments
│   │   ├── missing_person.py     # Missing Persons & Portrait Images
│   │   ├── case.py               # Cases, Assignments & Public Updates
│   │   ├── cctv.py               # CCTV Cameras & Detection Events
│   │   ├── ai_match.py           # 512-D Face Embeddings & Match Results
│   │   └── logs_and_notes.py     # Notifications, Notes & Audit Logs
│   ├── routes/
│   │   ├── auth_routes.py        # Login, Register, Logout
│   │   ├── user_routes.py        # Citizen Dashboard & Report Filing
│   │   ├── police_routes.py      # Police Dashboard, Cases & Alert Verification
│   │   ├── admin_routes.py       # Admin Control, Camera Config & Audits
│   │   ├── api_routes.py         # Full RESTful JSON API Endpoints
│   │   └── cctv_routes.py        # Multipart MJPEG Live Stream Feeds
│   ├── services/
│   │   ├── case_service.py       # Case lifecycle & biometric processing
│   │   ├── notification_service.py # Push alerts & audit logging
│   │   └── report_service.py     # Analytical aggregations & CSV export
│   ├── authentication/
│   │   └── decorators.py         # Role-based access control (@police_required, etc.)
│   ├── ai/
│   │   ├── face_detection.py     # Face boundary detection & normalization
│   │   ├── face_recognition.py   # 512-D feature vector extractor
│   │   └── face_matching.py      # Cosine similarity & threshold scoring
│   ├── cctv/
│   │   ├── video_processing.py   # Recorded CCTV video batch processor
│   │   └── camera_stream.py      # Thread-safe RTSP streamer & duplicate suppression
│   └── utils/
│       ├── file_helpers.py       # Secure media upload handlers
│       └── db_seed.py            # Automated database seeder with demo accounts
│
├── frontend/
│   ├── css/
│   │   └── style.css             # Law enforcement blue & white theme
│   ├── js/
│   │   ├── main.js               # Global helpers & preview scripts
│   │   ├── user_dashboard.js     # Citizen tracking interactions
│   │   ├── police_dashboard.js   # Match verification modal handlers
│   │   ├── admin_dashboard.js    # Chart.js analytics visualizations
│   │   └── cctv_monitor.js       # Live camera switching & video upload
│   ├── user/                     # Citizen portal views
│   ├── police/                   # Police operations portal views
│   ├── admin/                    # Administration portal views
│   ├── login.html                # Universal sign-in portal
│   ├── register.html             # Citizen registration
│   └── index.html                # Public landing page
│
├── uploads/
│   ├── missing_persons/          # Registered profile photos
│   ├── found_persons/            # Found individual queries
│   └── cctv_frames/              # Full video frames & cropped detections
│
├── database/
│   └── schema.sql                # Full MySQL schema (15 tables, indexes, FKs)
│
├── tests/
│   ├── test_auth.py              # Authentication & security test suite
│   ├── test_reports.py           # Dossier registration test suite
│   ├── test_ai_matching.py       # Biometric matching & ranking test suite
│   └── test_cctv.py              # CCTV stream & frame test suite
│
├── requirements.txt              # Pinned Python dependencies
├── run.py                        # Application entry point
├── .env.example                  # Environment template
└── README.md                     # Documentation
```

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | HTML5, CSS3, JavaScript (ES6+), Bootstrap 5.3, Font Awesome 6, Chart.js 4 |
| **Backend** | Python 3.11, Flask 3.1, Flask-SQLAlchemy 3.1, Flask-Login 0.6 |
| **Database** | MySQL (XAMPP / phpMyAdmin / MariaDB), SQLAlchemy ORM (with SQLite fallback) |
| **Artificial Intelligence** | OpenCV (Computer Vision), DeepFace (Facenet512), 512-D Embeddings, NumPy |
| **CCTV & Video** | OpenCV VideoCapture, RTSP Protocol, Multipart MJPEG Streaming |
| **Security** | Werkzeug PBKDF2 Hashing, Session Protection, Role-Based Access Control |

---

## 4. User Roles & Pre-configured Accounts

The application includes an automated database seeder (`app/utils/db_seed.py`) that initializes the system with pre-configured accounts:

| Role | Email Address | Password | Permissions |
|---|---|---|---|
| **Administrator** | `admin@findhope.org` | `AdminPassword123!` | Full control: user management, police commissioning, report approvals, CCTV camera registration, audit logs, system-wide analytics. |
| **Police Officer** | `officer.smith@police.gov` | `PolicePassword123!` | Law enforcement: case investigation dossiers, AI matching alerts review, match verification/rejection, found person matching, live CCTV monitoring. |
| **Surveillance Officer** | `inspector.lin@police.gov` | `PolicePassword123!` | Rapid response: CCTV stream monitoring, recorded video ingestion, alert notifications. |
| **Citizen / Family** | `robert.johnson@example.com` | `UserPassword123!` | Public citizen: submit missing person reports, upload photos, track case timeline, receive sighting notifications. |
| **Citizen / Family** | `elena.vance@example.com` | `UserPassword123!` | Public citizen: filed case MP-2026-2002 (Sophia Vance). |

---

## 5. Setup & Installation Guide

### Prerequisites
- **Python 3.10+** (Python 3.11 recommended)
- **XAMPP** (with Apache and MySQL enabled) or standalone MySQL Server
- **Git** & **VS Code**

### Step 1: Clone or Navigate to Project
```bash
cd "c:\Users\LTS\Desktop\FYP Find Hope"
```

### Step 2: Create and Activate Virtual Environment
```bash
# Windows PowerShell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### Step 3: Install Required Dependencies
```bash
pip install -r requirements.txt
```

### Step 4: Configure Database in MySQL (XAMPP)
1. Start **Apache** and **MySQL** from the XAMPP Control Panel.
2. Open your browser and navigate to **phpMyAdmin**: `http://localhost/phpmyadmin/`.
3. Create a new database named:
   ```sql
   CREATE DATABASE missing_person_tracking CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```
4. Click on `missing_person_tracking` &gt; **Import** tab &gt; Choose `database/schema.sql` &gt; Click **Go**.
   *(Note: The application also features automatic table creation and self-healing SQLite fallback if MySQL is offline during offline testing).*

### Step 5: Configure Environment Variables
Copy `.env.example` to `.env` or set your preferred credentials:
```ini
FLASK_APP=run.py
FLASK_ENV=development
FLASK_DEBUG=1
SECRET_KEY=fyp-find-hope-secure-ai-cctv-secret-key-2026

# MySQL Connection (XAMPP defaults)
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=missing_person_tracking

AI_SIMILARITY_THRESHOLD=0.60
CCTV_FRAME_SAMPLE_RATE=10
CCTV_DUPLICATE_INTERVAL_SEC=30
```

### Step 6: Start the Application
```bash
python run.py
```
Open your browser and visit: **`http://127.0.0.1:5000`**

---

## 6. System Workflow & Features

```
Citizen Files Report (Photo + Details)
               │
               ▼
   AI Facial Embedding Extractor
   (Generates 512-D Biometric Vector)
               │
               ▼
      MySQL Central Database
               │
               ▼
CCTV Surveillance (Live RTSP & Recorded Video)
               │
               ▼
  Cosine Similarity Matching (Threshold >= 0.60)
               │
               ▼
   Police AI Matching Alert Generated
               │
               ▼
  Mandatory Officer Visual Review & Verification
       ├── Verified Match ──► Family Notification & Unit Response
       └── Rejected Match ──► Marked False Positive with Audit Note
```

### 1. Citizen Portal
- **Home Page**: System introduction, How It Works, Features, and Emergency contacts.
- **File Report**: Multi-step form capturing physical traits, last seen data, and portrait photo with instant client preview.
- **Live Case Tracking**: Real-time status milestones, assigned detective, and police-approved CCTV sightings.
- **Notifications**: Instant alerts when report status changes or sightings are verified.

### 2. Police Operations Portal
- **Dossier Management**: Review missing persons, assign investigating officers, and change case status.
- **AI Alert Terminal**: Side-by-side comparison of registered portrait vs detected CCTV face crop with algorithmic confidence score.
- **Found Person Biometric Scanner**: Upload photo of an unidentified individual to instantly query all registered active cases.
- **CCTV Hub**: Switch live camera nodes, start/stop background AI monitoring, and upload recorded footage for frame sampling.

### 3. Administrator Console
- **User Administration**: Activate/deactivate accounts, assign roles, create users.
- **Police Commissioning**: Register officers with badge numbers, ranks, and station precincts.
- **CCTV Infrastructure**: Manage cameras, configure RTSP streams securely (stream credentials masked in frontend).
- **System Audit Trail**: Complete immutable audit log capturing every login, report submission, and verification decision.

---

## 7. RESTful API Reference

The application provides a structured RESTful API under `/api/`:

| Endpoint | Method | Role | Description |
|---|---|---|---|
| `/api/register` | `POST` | Public | Register new citizen user account |
| `/api/login` | `POST` | Public | Authenticate user & start session |
| `/api/logout` | `POST` | Auth | Terminate user session |
| `/api/profile` | `GET`, `PUT` | Auth | Get or update profile details |
| `/api/missing-persons` | `GET`, `POST` | Auth | List or register missing person dossiers |
| `/api/missing-persons/<id>` | `GET`, `PUT`, `DELETE` | Auth / Admin | Retrieve, edit, or delete dossier |
| `/api/face-recognition/match` | `POST` | Police / Admin | Compare face against registered biometric database |
| `/api/cctv/cameras` | `GET`, `POST` | Auth / Admin | List or register CCTV camera streams |
| `/api/cctv/start-monitoring` | `POST` | Police / Admin | Activate background AI surveillance on a camera |
| `/api/cctv/stop-monitoring` | `POST` | Police / Admin | Deactivate background monitoring |
| `/api/cctv/upload-video` | `POST` | Police / Admin | Ingest and process recorded video footage |
| `/api/cctv/detections` | `GET` | Police / Admin | Retrieve recent CCTV detection log |
| `/api/police/cases` | `GET` | Police / Admin | Retrieve all investigation cases |
| `/api/police/cases/<id>/status`| `PUT` | Police / Admin | Update case investigation status |
| `/api/police/cases/<id>/notes` | `POST` | Police / Admin | Add confidential investigation notes |
| `/api/police/matches/<id>/verify`| `PUT` | Police / Admin | Confirm or reject AI match with officer notes |
| `/api/analytics/overview` | `GET` | Auth | Get aggregated system metrics |
| `/api/reports/export/csv` | `GET` | Police / Admin | Export case records to CSV file |

---

## 8. Automated Testing

Run the test suite to verify authentication, report filing, AI face matching, and CCTV streaming:

```bash
python -m unittest discover tests
```

---

## 9. Security & Compliance
- **Passphrase Security**: Passwords hashed using PBKDF2 with SHA-256 salts.
- **Access Control**: Role-based access decorators (`@user_required`, `@police_required`, `@admin_required`).
- **Credential Protection**: RTSP passwords and stream credentials are never exposed in client HTML or JavaScript.
- **Audit Logging**: Every sensitive action (login, status change, verification) is recorded in `activity_logs`.
- **Duplicate Suppression**: 30-second window prevents repetitive duplicate alerts for the same individual on camera feeds.
