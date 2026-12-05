from datetime import datetime
from . import db

class MissingPerson(db.Model):
    __tablename__ = 'missing_persons'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    case_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.Enum('Male', 'Female', 'Other', name='gender_types'), nullable=False)
    height = db.Column(db.String(50), nullable=True)
    weight = db.Column(db.String(50), nullable=True)
    blood_group = db.Column(db.String(10), nullable=True)
    physical_appearance = db.Column(db.Text, nullable=True)
    identification_marks = db.Column(db.Text, nullable=True)
    last_seen_location = db.Column(db.String(255), nullable=False, index=True)
    last_seen_date = db.Column(db.Date, nullable=False)
    last_seen_time = db.Column(db.Time, nullable=True)
    clothing_description = db.Column(db.Text, nullable=True)
    additional_information = db.Column(db.Text, nullable=True)
    relationship = db.Column(db.String(100), nullable=True)
    primary_photo = db.Column(db.String(255), nullable=True)
    status = db.Column(
        db.Enum('Pending', 'Approved', 'Active', 'Under Investigation', 'Found', 'Closed', 'Rejected', name='mp_status_types'),
        nullable=False,
        default='Pending',
        index=True
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    reporter = db.relationship('User', back_populates='reported_missing_persons')
    images = db.relationship('MissingPersonImage', back_populates='missing_person', cascade='all, delete-orphan')
    case = db.relationship('Case', back_populates='missing_person', uselist=False, cascade='all, delete-orphan')
    embeddings = db.relationship('FaceEmbedding', back_populates='missing_person', cascade='all, delete-orphan')
    matches = db.relationship('AiMatchResult', back_populates='missing_person', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'case_number': self.case_number,
            'reporter_id': self.reporter_id,
            'reporter_name': self.reporter.full_name if self.reporter else None,
            'reporter_phone': self.reporter.phone if self.reporter else None,
            'reporter_email': self.reporter.email if self.reporter else None,
            'relationship': self.relationship,
            'full_name': self.full_name,
            'age': self.age,
            'gender': self.gender,
            'height': self.height,
            'weight': self.weight,
            'blood_group': self.blood_group,
            'physical_appearance': self.physical_appearance,
            'identification_marks': self.identification_marks,
            'last_seen_location': self.last_seen_location,
            'last_seen_date': self.last_seen_date.strftime('%Y-%m-%d') if self.last_seen_date else None,
            'last_seen_time': self.last_seen_time.strftime('%H:%M:%S') if self.last_seen_time else None,
            'clothing_description': self.clothing_description,
            'additional_information': self.additional_information,
            'primary_photo': self.primary_photo,
            'status': self.status,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None,
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else None
        }

class MissingPersonImage(db.Model):
    __tablename__ = 'missing_person_images'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    missing_person_id = db.Column(db.Integer, db.ForeignKey('missing_persons.id', ondelete='CASCADE'), nullable=False)
    image_path = db.Column(db.String(255), nullable=False)
    image_type = db.Column(db.String(50), nullable=False, default='profile')
    is_primary = db.Column(db.Boolean, nullable=False, default=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    missing_person = db.relationship('MissingPerson', back_populates='images')

    def to_dict(self):
        return {
            'id': self.id,
            'missing_person_id': self.missing_person_id,
            'image_path': self.image_path,
            'image_type': self.image_type,
            'is_primary': self.is_primary,
            'uploaded_at': self.uploaded_at.strftime('%Y-%m-%d %H:%M:%S') if self.uploaded_at else None
        }
