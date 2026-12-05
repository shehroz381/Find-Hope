import os
import random
from datetime import datetime
from flask import current_app
from app.models import db, MissingPerson, MissingPersonImage, Case, CaseAssignment, CaseUpdate, InvestigationNote, FaceEmbedding, AiMatchResult
from app.services.notification_service import NotificationService, LogService
from app.ai.face_detection import FaceDetector
from app.ai.face_recognition import FaceFeatureExtractor
from app.ai.face_trainer import FaceBiometricTrainer

class CaseService:
    @staticmethod
    def generate_case_number():
        """
        Generates standard Case Number e.g. MP-2026-4821
        """
        year = datetime.utcnow().year
        rand_num = random.randint(1000, 9999)
        case_no = f"MP-{year}-{rand_num}"
        while MissingPerson.query.filter_by(case_number=case_no).first() is not None:
            rand_num = random.randint(1000, 9999)
            case_no = f"MP-{year}-{rand_num}"
        return case_no

    @classmethod
    def register_missing_person(cls, reporter_id, data, photo_web_path, photo_disk_path, ip_address=None):
        """
        Processes full missing person registration:
        - Creates record
        - Runs face detection and feature extraction
        - Creates Case record
        - Sends notifications and logs
        """
        case_number = cls.generate_case_number()
        
        # Parse date and time safely
        ls_date = data.get('last_seen_date')
        if isinstance(ls_date, str):
            ls_date = datetime.strptime(ls_date, '%Y-%m-%d').date()

        ls_time = data.get('last_seen_time')
        if isinstance(ls_time, str) and ls_time.strip():
            try:
                ls_time = datetime.strptime(ls_time.strip(), '%H:%M').time()
            except Exception:
                try:
                    ls_time = datetime.strptime(ls_time.strip(), '%H:%M:%S').time()
                except Exception:
                    ls_time = None
        else:
            ls_time = None

        mp = MissingPerson(
            case_number=case_number,
            reporter_id=reporter_id,
            full_name=data.get('full_name'),
            age=int(data.get('age', 0)),
            gender=data.get('gender', 'Other'),
            height=data.get('height'),
            weight=data.get('weight'),
            blood_group=data.get('blood_group'),
            physical_appearance=data.get('physical_appearance'),
            identification_marks=data.get('identification_marks'),
            last_seen_location=data.get('last_seen_location'),
            last_seen_date=ls_date,
            last_seen_time=ls_time,
            clothing_description=data.get('clothing_description'),
            additional_information=data.get('additional_information'),
            relationship=data.get('relationship'),
            primary_photo=photo_web_path,
            status='Pending'
        )
        db.session.add(mp)
        db.session.flush()

        # Add image record
        mp_img = MissingPersonImage(
            missing_person_id=mp.id,
            image_path=photo_web_path,
            image_type='profile',
            is_primary=True
        )
        db.session.add(mp_img)
        db.session.flush()

        # Extract and store trained facial embedding prototype (facial features only)
        trainer = FaceBiometricTrainer(
            model_name=current_app.config.get('AI_MODEL_NAME', 'Facenet512'),
            similarity_threshold=current_app.config.get('AI_SIMILARITY_THRESHOLD', 0.60)
        )

        try:
            crop_filename = f"crop_{os.path.basename(photo_disk_path)}"
            crop_disk_path = os.path.join(os.path.dirname(photo_disk_path), crop_filename)
            embedding_vector, meta = trainer.train_person_prototype(photo_disk_path, save_crop_path=crop_disk_path)

            face_emb = FaceEmbedding(
                missing_person_id=mp.id,
                image_id=mp_img.id,
                source_type='missing_person',
                model_name=meta['model_name'],
                face_confidence=float(meta['confidence']),
                bounding_box=meta['bbox_str']
            )
            face_emb.set_vector(embedding_vector)
            db.session.add(face_emb)
        except Exception as e:
            current_app.logger.warning(f"Feature extraction note: {e}")

        # Create associated Case
        case = Case(
            case_number=case_number,
            missing_person_id=mp.id,
            priority='High',
            status='Pending'
        )
        db.session.add(case)
        db.session.commit()

        # Send notifications
        NotificationService.send_notification(
            user_id=reporter_id,
            title="Missing Person Report Submitted",
            message=f"Your report for {mp.full_name} (Case #{case_number}) has been registered and is pending verification.",
            notif_type='status_change',
            link_url=f"/user/track-case?case_number={case_number}"
        )

        NotificationService.notify_police_officers(
            title="New Missing Person Case Filed",
            message=f"Case #{case_number} registered for {mp.full_name}, Last seen at {mp.last_seen_location}.",
            notif_type='alert',
            link_url=f"/police/cases"
        )

        LogService.log_activity(
            user_id=reporter_id,
            action="REPORT_SUBMITTED",
            entity_type="missing_person",
            entity_id=mp.id,
            details=f"Submitted missing person report for {mp.full_name} (Case: {case_number})",
            ip_address=ip_address
        )

        return mp, case
