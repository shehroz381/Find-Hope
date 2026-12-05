# Blueprint package initialization
from .auth_routes import auth_bp
from .user_routes import user_bp
from .police_routes import police_bp
from .admin_routes import admin_bp
from .api_routes import api_bp
from .cctv_routes import cctv_bp

__all__ = ['auth_bp', 'user_bp', 'police_bp', 'admin_bp', 'api_bp', 'cctv_bp']
