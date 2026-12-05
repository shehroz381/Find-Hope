import cv2

try:
    if hasattr(cv2, 'utils') and hasattr(cv2.utils, 'logging'):
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
except Exception:
    pass

from .face_detection import FaceDetector
from .face_recognition import FaceFeatureExtractor
from .face_matching import FaceMatcher
from .face_trainer import FaceBiometricTrainer

__all__ = ['FaceDetector', 'FaceFeatureExtractor', 'FaceMatcher', 'FaceBiometricTrainer']
