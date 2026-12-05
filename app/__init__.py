import os
import logging
from flask import Flask, send_from_directory, render_template, redirect, url_for
from flask_login import LoginManager
from app.config import config_by_name
from app.models import db, User

login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except Exception:
        return None

def create_app(config_name='default'):
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    frontend_dir = os.path.join(base_dir, 'frontend')

    app = Flask(
        __name__,
        template_folder=frontend_dir,
        static_folder=frontend_dir,
        static_url_path='/static'
    )
    
    app.config.from_object(config_by_name.get(config_name, config_by_name['default']))

    # Ensure upload directories exist
    os.makedirs(app.config['MP_UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['FOUND_UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['CCTV_UPLOAD_FOLDER'], exist_ok=True)

    # Determine database URI (auto-create MySQL database if missing; fallback to SQLite if offline)
    if app.config.get('TESTING'):
        cur_uri = str(app.config.get('SQLALCHEMY_DATABASE_URI') or '')
        if not cur_uri or 'mysql' in cur_uri:
            app.config['SQLALCHEMY_DATABASE_URI'] = app.config.get('SQLITE_URI')
    else:
        # Check MySQL and ensure the target database exists automatically
        try:
            import pymysql
            host = app.config.get('DB_HOST', '127.0.0.1')
            port = int(app.config.get('DB_PORT', 3306))
            user = app.config.get('DB_USER', 'root')
            password = app.config.get('DB_PASSWORD', '')
            db_name = app.config.get('DB_NAME', 'missing_person_tracking')

            conn = pymysql.connect(host=host, port=port, user=user, password=password, connect_timeout=1.5)
            with conn.cursor() as cursor:
                cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
            conn.commit()
            conn.close()
            app.logger.info(f"Connected to MySQL and verified database '{db_name}'.")
        except Exception as e:
            app.logger.warning(f"MySQL not accessible on port 3306 ({e}). Operating with local SQLite database.")
            app.config['SQLALCHEMY_DATABASE_URI'] = app.config['SQLITE_URI']

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)

    with app.app_context():
        try:
            db.create_all()
        except Exception as e:
            app.logger.warning(f"Initial table check note: {e}")

    # Configure media upload serving
    @app.route('/uploads/<path:filename>')
    def serve_upload(filename):
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

    # Register Blueprints
    from app.routes.auth_routes import auth_bp
    from app.routes.user_routes import user_bp
    from app.routes.police_routes import police_bp
    from app.routes.admin_routes import admin_bp
    from app.routes.api_routes import api_bp
    from app.routes.cctv_routes import cctv_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp, url_prefix='/user')
    app.register_blueprint(police_bp, url_prefix='/police')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(cctv_bp, url_prefix='/cctv')

    # Home route
    @app.route('/')
    def index():
        return render_template('index.html')

    # Global context processor for notification badges & current year
    @app.context_processor
    def inject_global_data():
        from flask_login import current_user
        from datetime import datetime
        from app.models import Notification
        unread_count = 0
        if current_user and current_user.is_authenticated:
            unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
        return {
            'current_year': datetime.utcnow().year,
            'unread_notifications_count': unread_count
        }

    return app
