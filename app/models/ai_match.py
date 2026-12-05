import json
from datetime import datetime
from . import db

class FaceEmbedding(db.Model):
    __tablename__ = 'face_embeddings'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    missing_person_id = db.Column(db.Integer, db.ForeignKey('missing_persons.id', ondelete='CASCADE'), nullable=True)
    image_id = db.Column(db.Integer, db.ForeignKey('missing_person_images.id', ondelete='SET NULL'), nullable=True)
    source_type = db.Column(db.Enum('missing_person', 'found_person', 'cctv_frame', name='fe_source_types'), nullable=False, default='missing_person', index=True)
    model_name = db.Column(db.String(100), nullable=False, default='Facenet512')
    embedding_json = db.Column(db.Text, nullable=False)
    embedding_dim = db.Column(db.Integer, nullable=False, default=512)
    face_confidence = db.Column(db.Float, nullable=False, default=1.0)
    bounding_box = db.Column(db.String(100), nullable=True)  # "x,y,w,h"
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    missing_person = db.relationship('MissingPerson', back_populates='embeddings')
    image = db.relationship('MissingPersonImage')

    def set_vector(self, vector):
        if hasattr(vector, 'tolist'):
            vector = vector.tolist()
        self.embedding_json = json.dumps(vector)
        self.embedding_dim = len(vector)

    def get_vector(self):
        try:
            return json.loads(self.embedding_json)
        except Exception:
            return []

    def to_dict(self):
        return {
            'id': self.id,
            'missing_person_id': self.missing_person_id,
            'source_type': self.source_type,
            'model_name': self.model_name,
            'embedding_dim': self.embedding_dim,
            'face_confidence': self.face_confidence,
            'bounding_box': self.bounding_box,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }

class AiMatchResult(db.Model):
    __tablename__ = 'ai_match_results'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    detection_id = db.Column(db.Integer, db.ForeignKey('cctv_detections.id', ondelete='CASCADE'), nullable=True)
    missing_person_id = db.Column(db.Integer, db.ForeignKey('missing_persons.id', ondelete='CASCADE'), nullable=False)
    case_id = db.Column(db.Integer, db.ForeignKey('cases.id', ondelete='SET NULL'), nullable=True)
    similarity_score = db.Column(db.Float, nullable=False, index=True)
    distance_metric = db.Column(db.String(50), nullable=False, default='cosine')
    distance_value = db.Column(db.Float, nullable=False)
    verification_status = db.Column(
        db.Enum('Possible Match', 'Under Police Verification', 'Verified Match', 'Rejected Match', name='verification_statuses'),
        nullable=False,
        default='Possible Match',
        index=True
    )
    verified_by = db.Column(db.Integer, db.ForeignKey('police_officers.id', ondelete='SET NULL'), nullable=True)
    verification_notes = db.Column(db.Text, nullable=True)
    verified_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    detection = db.relationship('CctvDetection', back_populates='matches')
    missing_person = db.relationship('MissingPerson', back_populates='matches')
    case = db.relationship('Case', back_populates='matches')
    verifier = db.relationship('PoliceOfficer', back_populates='verified_matches')

    def to_dict(self):
        crop_path = self.detection.crop_face_path if self.detection else None
        frame_path = self.detection.frame_path if self.detection else None
        mp_photo = self.missing_person.primary_photo if self.missing_person else None

        if crop_path:
            crop_path = str(crop_path).lstrip('/')
        if frame_path:
            frame_path = str(frame_path).lstrip('/')
        if mp_photo:
            mp_photo = str(mp_photo).lstrip('/')
        if not crop_path and frame_path:
            crop_path = frame_path

        if self.detection and self.detection.camera:
            cam_code = self.detection.camera.camera_code
        elif self.detection and self.detection.video_source_type == 'Live_RTSP':
            cam_code = 'CAM-LAPTOP-01'
        else:
            cam_code = 'N/A'

        location = self.detection.location if self.detection else 'Unknown'
        det_time = self.detection.detection_timestamp.strftime('%Y-%m-%d %H:%M:%S') if (self.detection and self.detection.detection_timestamp) else None
        resolved_case_id = self.case_id or (self.missing_person.case.id if (self.missing_person and self.missing_person.case) else None)

        return {
            'id': self.id,
            'detection_id': self.detection_id,
            'missing_person_id': self.missing_person_id,
            'missing_person_name': self.missing_person.full_name if self.missing_person else 'Unknown',
            'missing_person_photo': mp_photo,
            'case_id': resolved_case_id,
            'case_number': self.case.case_number if self.case else (self.missing_person.case_number if self.missing_person else None),
            'detected_face_photo': crop_path,
            'detected_frame_photo': frame_path,
            'camera_code': cam_code,
            'location': location,
            'detection_timestamp': det_time,
            'similarity_score': round(self.similarity_score, 4),
            'similarity_percent': f"{round(self.similarity_score * 100, 1)}%",
            'distance_metric': self.distance_metric,
            'distance_value': round(self.distance_value, 4),
            'verification_status': self.verification_status,
            'verified_by': self.verified_by,
            'verifier_name': self.verifier.user.full_name if (self.verifier and self.verifier.user) else None,
            'verification_notes': self.verification_notes,
            'verified_at': self.verified_at.strftime('%Y-%m-%d %H:%M:%S') if self.verified_at else None,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }
