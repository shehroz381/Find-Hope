from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

from .user import User
from .police import PoliceDepartment, PoliceOfficer
from .missing_person import MissingPerson, MissingPersonImage
from .case import Case, CaseAssignment, CaseUpdate
from .cctv import CctvCamera, CctvDetection
from .ai_match import FaceEmbedding, AiMatchResult
from .logs_and_notes import Notification, InvestigationNote, ActivityLog

__all__ = [
    'db',
    'User',
    'PoliceDepartment',
    'PoliceOfficer',
    'MissingPerson',
    'MissingPersonImage',
    'Case',
    'CaseAssignment',
    'CaseUpdate',
    'CctvCamera',
    'CctvDetection',
    'FaceEmbedding',
    'AiMatchResult',
    'Notification',
    'InvestigationNote',
    'ActivityLog'
]
