import os
import cv2
import numpy as np
from datetime import datetime, date, time
from app.models import (
    db, User, PoliceDepartment, PoliceOfficer, MissingPerson,
    MissingPersonImage, Case, CaseAssignment, CaseUpdate,
    FaceEmbedding, CctvCamera, CctvDetection, AiMatchResult,
    Notification, InvestigationNote, ActivityLog
)
from app.ai.face_recognition import FaceFeatureExtractor
from app.ai.face_trainer import FaceBiometricTrainer

def create_sample_avatar(path, text, bg_color=(45, 90, 160), variant=0):
    """
    Creates a clean, identifiable portrait canvas for testing AI detection & matching.
    Supports distinct facial geometry variants so neural facial encoders differentiate profiles.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img = np.zeros((300, 300, 3), dtype=np.uint8)
    img[:] = bg_color

    if variant == 1:
        # Variant 1: Young male (wider jaw, dark brown hair, thick brows, light beard shadow)
        cv2.ellipse(img, (150, 142), (82, 108), 0, 0, 360, (226, 208, 192), -1)
        # Subtle stubble / jaw shadow
        cv2.ellipse(img, (150, 200), (62, 46), 0, 0, 180, (198, 180, 165), -1)
        # Eyes & thick brows
        cv2.circle(img, (118, 124), 10, (48, 32, 22), -1)
        cv2.circle(img, (182, 124), 10, (48, 32, 22), -1)
        cv2.line(img, (104, 105), (132, 107), (42, 28, 18), 5)
        cv2.line(img, (168, 107), (196, 105), (42, 28, 18), 5)
        # Nose & mouth
        cv2.line(img, (150, 125), (150, 162), (175, 145, 125), 4)
        cv2.ellipse(img, (150, 188), (26, 10), 0, 0, 180, (145, 65, 65), 3)
        # Hair
        cv2.ellipse(img, (150, 76), (84, 42), 0, 180, 360, (42, 26, 16), -1)
    elif variant == 2:
        # Variant 2: Female teen (narrower face, long lighter hair, arched brows, cheek mole)
        cv2.ellipse(img, (86, 158), (24, 92), 0, 0, 360, (130, 178, 215), -1)
        cv2.ellipse(img, (214, 158), (24, 92), 0, 0, 360, (130, 178, 215), -1)
        cv2.ellipse(img, (150, 140), (70, 98), 0, 0, 360, (238, 222, 210), -1)
        # Eyes & thin arched brows
        cv2.circle(img, (124, 126), 11, (115, 70, 45), -1)
        cv2.circle(img, (176, 126), 11, (115, 70, 45), -1)
        cv2.ellipse(img, (124, 110), (14, 4), 0, 190, 350, (95, 75, 55), 2)
        cv2.ellipse(img, (176, 110), (14, 4), 0, 190, 350, (95, 75, 55), 2)
        # Nose, mouth & mole on right cheek
        cv2.line(img, (150, 128), (150, 156), (185, 155, 138), 2)
        cv2.ellipse(img, (150, 182), (20, 10), 0, 0, 180, (165, 70, 80), 3)
        cv2.circle(img, (182, 162), 3, (60, 40, 35), -1)
        # Blonde hair cap
        cv2.ellipse(img, (150, 74), (76, 40), 0, 180, 360, (135, 182, 220), -1)
    elif variant == 3:
        # Variant 3: Elderly male (grey hair temples, silver glasses, grey moustache)
        cv2.ellipse(img, (150, 142), (82, 102), 0, 0, 360, (224, 212, 200), -1)
        # Eyes & silver glasses rim
        cv2.circle(img, (118, 126), 9, (55, 55, 55), -1)
        cv2.circle(img, (182, 126), 9, (55, 55, 55), -1)
        cv2.rectangle(img, (100, 114), (138, 138), (120, 125, 130), 2)
        cv2.rectangle(img, (162, 114), (200, 138), (120, 125, 130), 2)
        cv2.line(img, (138, 125), (162, 125), (120, 125, 130), 2)
        # Moustache & mouth
        cv2.line(img, (150, 125), (150, 160), (170, 145, 135), 3)
        cv2.ellipse(img, (150, 172), (30, 8), 0, 180, 360, (185, 185, 185), -1)
        cv2.ellipse(img, (150, 190), (22, 8), 0, 0, 180, (140, 80, 80), 2)
        # Receding grey hair
        cv2.ellipse(img, (80, 110), (14, 30), 0, 0, 360, (175, 175, 175), -1)
        cv2.ellipse(img, (220, 110), (14, 30), 0, 0, 360, (175, 175, 175), -1)
    else:
        # Draw default face oval silhouette
        cv2.ellipse(img, (150, 140), (80, 105), 0, 0, 360, (230, 215, 200), -1)
        # Eyes
        cv2.circle(img, (120, 125), 10, (50, 30, 20), -1)
        cv2.circle(img, (180, 125), 10, (50, 30, 20), -1)
        # Nose
        cv2.line(img, (150, 125), (150, 160), (180, 150, 130), 3)
        # Mouth
        cv2.ellipse(img, (150, 185), (28, 12), 0, 0, 180, (150, 60, 60), 3)
        # Hair
        cv2.ellipse(img, (150, 85), (85, 45), 0, 180, 360, (40, 25, 15), -1)

    # Name Banner
    cv2.rectangle(img, (0, 260), (300, 300), (20, 20, 20), -1)
    cv2.putText(img, text, (15, 288), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

    cv2.imwrite(path, img)
    return img

def seed_database(app):
    """
    Populates the database with initial standard roles, departments, officers,
    cameras, sample missing person cases, embeddings, and alerts.
    """
    with app.app_context():
        # Ensure tables exist
        db.create_all()

        # Check if already seeded
        if User.query.filter(User.email.in_(['admin@gmail.com', 'admin@findhope.org'])).first():
            # Ensure stored embeddings are trained/synced with the active Facenet512 model
            try:
                trainer = FaceBiometricTrainer(
                    model_name=app.config.get('AI_MODEL_NAME', 'Facenet512'),
                    similarity_threshold=app.config.get('AI_SIMILARITY_THRESHOLD', 0.60)
                )
                trainer.train_and_sync_database_embeddings(base_dir=os.path.dirname(app.config['UPLOAD_FOLDER']))
            except Exception as sync_err:
                print(f"[WARN] Biometric embedding sync note: {sync_err}")
            print("[INFO] Database already seeded. Skipping initial seeding.")
            return

        print("[INFO] Seeding initial data for Missing Person Tracking System...")

        upload_base = app.config['UPLOAD_FOLDER']
        mp_dir = os.path.join(upload_base, 'missing_persons')
        cctv_dir = os.path.join(upload_base, 'cctv_frames')
        os.makedirs(mp_dir, exist_ok=True)
        os.makedirs(cctv_dir, exist_ok=True)

        # 1. Police Departments
        dept1 = PoliceDepartment(
            name="Metropolitan Police - Central Command",
            department_code="NYPD-CENTRAL-01",
            city="New York",
            state="NY",
            contact_number="+1 (212) 555-0100",
            emergency_helpline="911",
            address="1 Police Plaza, Manhattan, NY"
        )
        dept2 = PoliceDepartment(
            name="City Surveillance & AI Rapid Response Unit",
            department_code="NYPD-SURV-02",
            city="New York",
            state="NY",
            contact_number="+1 (212) 555-0199",
            emergency_helpline="1-800-FIND-HOPE",
            address="350 5th Avenue, Surveillance Wing, NY"
        )
        db.session.add_all([dept1, dept2])
        db.session.flush()

        # 2. Users (Admin, Police Officers, General Users)
        admin_user = User(
            full_name="Chief Administrator Sarah Connor",
            email="admin@gmail.com",
            phone="+1 (555) 019-2831",
            address="HQ Administration Building, Floor 8",
            role="admin",
            is_active=True
        )
        admin_user.set_password("12345678")

        police_user1 = User(
            full_name="Detective John Smith",
            email="police@gmail.com",
            phone="+1 (555) 012-3456",
            address="Metropolitan Police Precinct 14",
            role="police",
            is_active=True
        )
        police_user1.set_password("12345678")

        police_user2 = User(
            full_name="Inspector Maya Lin",
            email="inspector.lin@police.gov",
            phone="+1 (555) 018-7744",
            address="AI Rapid Response Division",
            role="police",
            is_active=True
        )
        police_user2.set_password("PolicePassword123!")

        general_user1 = User(
            full_name="Shehroz Mehmood",
            email="rshehrozmehmood@gmail.com",
            phone="+1 (555) 014-8822",
            address="742 Evergreen Terrace, New York, NY",
            role="user",
            is_active=True
        )
        general_user1.set_password("shery381")

        general_user2 = User(
            full_name="Elena Vance",
            email="elena.vance@example.com",
            phone="+1 (555) 019-3311",
            address="120 Riverside Drive, Apt 4B, New York, NY",
            role="user",
            is_active=True
        )
        general_user2.set_password("UserPassword123!")

        db.session.add_all([admin_user, police_user1, police_user2, general_user1, general_user2])
        db.session.flush()

        # 3. Police Officers
        officer1 = PoliceOfficer(
            user_id=police_user1.id,
            badge_number="NYPD-9482",
            rank="Senior Detective",
            department_id=dept1.id,
            station_name="Precinct 14 - Manhattan South",
            is_verified=True
        )
        officer2 = PoliceOfficer(
            user_id=police_user2.id,
            badge_number="NYPD-7120",
            rank="Surveillance Inspector",
            department_id=dept2.id,
            station_name="Surveillance Operations HQ",
            is_verified=True
        )
        db.session.add_all([officer1, officer2])
        db.session.flush()

        # 4. CCTV Cameras
        cam0 = CctvCamera(
            camera_code="CAM-LAPTOP-01",
            camera_name="Laptop Built-in Camera (Officer Station)",
            location_name="Field Unit / Laptop Webcam",
            latitude=40.712800,
            longitude=-74.006000,
            rtsp_url="0",
            is_active=True,
            status="Online",
            fps=30,
            resolution="1280x720",
            department_id=dept1.id
        )
        cam1 = CctvCamera(
            camera_code="CAM-TS-01",
            camera_name="Times Square Broadway Crossing North",
            location_name="Broadway & 45th Street, Times Square",
            latitude=40.758896,
            longitude=-73.985130,
            rtsp_url="rtsp://admin:stream123@192.168.1.101:554/live/stream1",
            is_active=True,
            status="Online",
            fps=30,
            resolution="1920x1080",
            department_id=dept2.id
        )
        cam2 = CctvCamera(
            camera_code="CAM-GC-02",
            camera_name="Grand Central Terminal North Concourse",
            location_name="89 E 42nd St, Grand Central Terminal",
            latitude=40.752726,
            longitude=-73.977229,
            rtsp_url="rtsp://admin:stream123@192.168.1.102:554/live/stream1",
            is_active=True,
            status="Monitoring",
            fps=25,
            resolution="1920x1080",
            department_id=dept2.id
        )
        cam3 = CctvCamera(
            camera_code="CAM-PS-03",
            camera_name="Penn Station 7th Avenue Main Entrance",
            location_name="Penn Station, 7th Ave & 32nd St",
            latitude=40.750568,
            longitude=-73.993519,
            rtsp_url="rtsp://admin:stream123@192.168.1.103:554/live/stream1",
            is_active=True,
            status="Online",
            fps=25,
            resolution="1920x1080",
            department_id=dept1.id
        )
        cam4 = CctvCamera(
            camera_code="CAM-BB-04",
            camera_name="Brooklyn Bridge Pedestrian Walkway East",
            location_name="Brooklyn Bridge Promenade",
            latitude=40.706086,
            longitude=-73.996864,
            rtsp_url="rtsp://admin:stream123@192.168.1.104:554/live/stream1",
            is_active=True,
            status="Online",
            fps=30,
            resolution="1920x1080",
            department_id=dept1.id
        )
        db.session.add_all([cam0, cam1, cam2, cam3, cam4])
        db.session.flush()

        # 5. Activity log (clean initial state without pre-seeded fake cases)
        log1 = ActivityLog(
            user_id=admin_user.id,
            action="SYSTEM_INITIALIZATION",
            entity_type="system",
            details="System databases, surveillance nodes, and AI facial models initialized."
        )
        db.session.add(log1)

        db.session.commit()
        print("[INFO] Database successfully initialized with accounts, officers, and CCTV nodes (clean cases state).")
