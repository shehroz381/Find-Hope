from datetime import datetime
from . import db

class Case(db.Model):
    __tablename__ = 'cases'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    case_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    missing_person_id = db.Column(db.Integer, db.ForeignKey('missing_persons.id', ondelete='CASCADE'), unique=True, nullable=False)
    priority = db.Column(db.Enum('Low', 'Medium', 'High', 'Critical', name='case_priorities'), nullable=False, default='High')
    status = db.Column(db.Enum('Pending', 'Active', 'Under Investigation', 'Resolved', 'Closed', 'Rejected', name='case_statuses'), nullable=False, default='Pending', index=True)
    lead_officer_id = db.Column(db.Integer, db.ForeignKey('police_officers.id', ondelete='SET NULL'), nullable=True)
    resolution_summary = db.Column(db.Text, nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    missing_person = db.relationship('MissingPerson', back_populates='case')
    lead_officer = db.relationship('PoliceOfficer', foreign_keys=[lead_officer_id])
    assignments = db.relationship('CaseAssignment', back_populates='case', cascade='all, delete-orphan')
    updates = db.relationship('CaseUpdate', back_populates='case', cascade='all, delete-orphan', order_by='desc(CaseUpdate.created_at)')
    notes = db.relationship('InvestigationNote', back_populates='case', cascade='all, delete-orphan')
    matches = db.relationship('AiMatchResult', back_populates='case')

    def to_dict(self):
        return {
            'id': self.id,
            'case_number': self.case_number,
            'missing_person_id': self.missing_person_id,
            'missing_person_name': self.missing_person.full_name if self.missing_person else None,
            'missing_person_photo': self.missing_person.primary_photo if self.missing_person else None,
            'priority': self.priority,
            'status': self.status,
            'lead_officer_id': self.lead_officer_id,
            'lead_officer_name': self.lead_officer.user.full_name if (self.lead_officer and self.lead_officer.user) else None,
            'lead_officer_badge': self.lead_officer.badge_number if self.lead_officer else None,
            'resolution_summary': self.resolution_summary,
            'resolved_at': self.resolved_at.strftime('%Y-%m-%d %H:%M:%S') if self.resolved_at else None,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None,
            'updated_at': self.updated_at.strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else None
        }

class CaseAssignment(db.Model):
    __tablename__ = 'case_assignments'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    case_id = db.Column(db.Integer, db.ForeignKey('cases.id', ondelete='CASCADE'), nullable=False)
    officer_id = db.Column(db.Integer, db.ForeignKey('police_officers.id', ondelete='CASCADE'), nullable=False)
    assigned_by = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    role_in_case = db.Column(db.String(100), nullable=False, default='Investigating Officer')
    assigned_at = db.Column(db.DateTime, default=datetime.utcnow)

    case = db.relationship('Case', back_populates='assignments')
    officer = db.relationship('PoliceOfficer', back_populates='assigned_cases')
    assigner = db.relationship('User')

    def to_dict(self):
        return {
            'id': self.id,
            'case_id': self.case_id,
            'officer_id': self.officer_id,
            'officer_name': self.officer.user.full_name if (self.officer and self.officer.user) else None,
            'officer_badge': self.officer.badge_number if self.officer else None,
            'role_in_case': self.role_in_case,
            'assigned_at': self.assigned_at.strftime('%Y-%m-%d %H:%M:%S') if self.assigned_at else None
        }

class CaseUpdate(db.Model):
    __tablename__ = 'case_updates'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    case_id = db.Column(db.Integer, db.ForeignKey('cases.id', ondelete='CASCADE'), nullable=False)
    updated_by = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    is_public = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    case = db.relationship('Case', back_populates='updates')
    author = db.relationship('User')

    def to_dict(self):
        return {
            'id': self.id,
            'case_id': self.case_id,
            'updated_by': self.updated_by,
            'author_name': self.author.full_name if self.author else None,
            'title': self.title,
            'description': self.description,
            'is_public': self.is_public,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None
        }
