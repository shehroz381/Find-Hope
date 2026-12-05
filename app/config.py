import os
import tempfile
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'find-hope-ai-surveillance-2026-secret-key-salt')
    
    # Upload directories
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
    MP_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'missing_persons')
    FOUND_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'found_persons')
    CCTV_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'cctv_frames')
    MAX_CONTENT_LENGTH = 32 * 1024 * 1024  # 32MB max
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'jfif', 'bmp', 'tif', 'tiff', 'mp4', 'avi', 'mov', 'mkv'}

    # Database Configuration
    DB_HOST = os.environ.get('DB_HOST', '127.0.0.1')
    DB_PORT = os.environ.get('DB_PORT', '3306')
    DB_USER = os.environ.get('DB_USER', 'root')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', '')
    DB_NAME = os.environ.get('DB_NAME', 'missing_person_tracking')
    
    # Primary MySQL connection string
    MYSQL_URI = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    # Fallback SQLite connection string for offline testing/no-mysql environment
    SQLITE_URI = f"sqlite:///{os.path.join(BASE_DIR, 'missing_person_tracking.db')}"
    
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL', MYSQL_URI)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_recycle': 280,
        'pool_pre_ping': True
    }

    # AI & CCTV parameters
    AI_SIMILARITY_THRESHOLD = float(os.environ.get('AI_SIMILARITY_THRESHOLD', 0.60))
    AI_MODEL_NAME = os.environ.get('AI_MODEL_NAME', 'Facenet512')
    AI_DISTANCE_METRIC = os.environ.get('AI_DISTANCE_METRIC', 'cosine')
    CCTV_FRAME_SAMPLE_RATE = int(os.environ.get('CCTV_FRAME_SAMPLE_RATE', 10))
    CCTV_DUPLICATE_INTERVAL_SEC = int(os.environ.get('CCTV_DUPLICATE_INTERVAL_SEC', 30))

class DevelopmentConfig(Config):
    DEBUG = True

class ProductionConfig(Config):
    DEBUG = False

class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    UPLOAD_FOLDER = os.path.join(tempfile.gettempdir(), 'findhope_test_uploads')
    MP_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'missing_persons')
    FOUND_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'found_persons')
    CCTV_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'cctv_frames')
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_ENGINE_OPTIONS = {}

config_by_name = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}
