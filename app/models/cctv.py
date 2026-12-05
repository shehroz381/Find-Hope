from datetime import datetime
from . import db

class CctvCamera(db.Model):
    __tablename__ = 'cctv_cameras'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    camera_code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    camera_name = db.Column(db.String(150), nullable=False)
    location_name = db.Column(db.String(255), nullable=False)
    latitude = db.Column(db.Numeric(10, 8), nullable=True)
    longitude = db.Column(db.Numeric(11, 8), nullable=True)
    rtsp_url = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    status = db.Column(db.Enum('Online', 'Offline', 'Monitoring', 'Error', name='camera_statuses'), nullable=False, default='Online', index=True)
    fps = db.Column(db.Integer, nullable=False, default=25)
    resolution = db.Column(db.String(50), nullable=False, default='1920x1080')
    department_id = db.Column(db.Integer, db.ForeignKey('police_departments.id', ondelete='SET NULL'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    department = db.relationship('PoliceDepartment', back_populates='cameras')
    detections = db.relationship('CctvDetection', back_populates='camera', lazy='dynamic')

    def to_dict(self, mask_rtsp=True):
        rtsp = self.rtsp_url
        if mask_rtsp and rtsp and '@' in rtsp:
            # Mask credentials if present e.g. rtsp://user:pass@host:port/stream
            prefix, rest = rtsp.split('@', 1)
            scheme = prefix.split('://')[0]
            rtsp = f"{scheme}://***:***@{rest}"
        return {
            'id': self.id,
            'camera_code': self.camera_code,
            'camera_name': self.camera_name,
            'location_name': self.location_name,
            'latitude': float(self.latitude) if self.latitude else None,
            'longitude': float(self.longitude) if self.longitude else None,
            'rtsp_url': rtsp,
            'is_active': self.is_active,
            'status': self.status,
            'fps': self.fps,
            'resolution': self.resolution,
            'department_id': self.department_id,
            'department_name': self.department.name if self.department else None,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }

class CctvDetection(db.Model):
    __tablename__ = 'cctv_detections'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    camera_id = db.Column(db.Integer, db.ForeignKey('cctv_cameras.id', ondelete='SET NULL'), nullable=True)
    video_source_type = db.Column(db.Enum('Live_RTSP', 'Recorded_Video', 'Direct_Upload', name='video_sources'), nullable=False, default='Recorded_Video')
    frame_path = db.Column(db.String(255), nullable=False)
    crop_face_path = db.Column(db.String(255), nullable=False)
    detection_timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    location = db.Column(db.String(255), nullable=False, index=True)
    detected_faces_count = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    camera = db.relationship('CctvCamera', back_populates='detections')
    matches = db.relationship('AiMatchResult', back_populates='detection', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'camera_id': self.camera_id,
            'camera_code': self.camera.camera_code if self.camera else 'OFFLINE/MANUAL',
            'camera_name': self.camera.camera_name if self.camera else 'Manual / Video Upload',
            'video_source_type': self.video_source_type,
            'frame_path': self.frame_path,
            'crop_face_path': self.crop_face_path,
            'detection_timestamp': self.detection_timestamp.strftime('%Y-%m-%d %H:%M:%S') if self.detection_timestamp else None,
            'location': self.location,
            'detected_faces_count': self.detected_faces_count,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }
