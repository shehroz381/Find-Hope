from datetime import datetime
from . import db

class PoliceDepartment(db.Model):
    __tablename__ = 'police_departments'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(150), nullable=False)
    department_code = db.Column(db.String(50), unique=True, nullable=False)
    city = db.Column(db.String(100), nullable=False)
    state = db.Column(db.String(100), nullable=True)
    contact_number = db.Column(db.String(50), nullable=True)
    emergency_helpline = db.Column(db.String(50), nullable=True)
    address = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    officers = db.relationship('PoliceOfficer', back_populates='department', lazy='dynamic')
    cameras = db.relationship('CctvCamera', back_populates='department', lazy='dynamic')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'department_code': self.department_code,
            'city': self.city,
            'state': self.state,
            'contact_number': self.contact_number,
            'emergency_helpline': self.emergency_helpline,
            'address': self.address,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }

class PoliceOfficer(db.Model):
    __tablename__ = 'police_officers'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False)
    badge_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    rank = db.Column(db.String(80), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('police_departments.id', ondelete='SET NULL'), nullable=True)
    station_name = db.Column(db.String(150), nullable=True)
    is_verified = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', back_populates='police_profile')
    department = db.relationship('PoliceDepartment', back_populates='officers')
    assigned_cases = db.relationship('CaseAssignment', back_populates='officer', lazy='dynamic')
    investigation_notes = db.relationship('InvestigationNote', back_populates='officer', lazy='dynamic')
    verified_matches = db.relationship('AiMatchResult', back_populates='verifier', lazy='dynamic')

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'full_name': self.user.full_name if self.user else None,
            'email': self.user.email if self.user else None,
            'phone': self.user.phone if self.user else None,
            'badge_number': self.badge_number,
            'rank': self.rank,
            'department_id': self.department_id,
            'department_name': self.department.name if self.department else None,
            'station_name': self.station_name,
            'is_verified': self.is_verified,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }
