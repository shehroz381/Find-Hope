import os
import uuid
from werkzeug.utils import secure_filename
from flask import current_app

def allowed_file(filename, allowed_extensions=None):
    if allowed_extensions is None:
        allowed_extensions = current_app.config.get('ALLOWED_EXTENSIONS', {'png', 'jpg', 'jpeg', 'webp', 'mp4', 'avi', 'mov', 'mkv'})
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_extensions

def save_uploaded_media(file_obj, subfolder='missing_persons'):
    """
    Saves an uploaded file to the configured subfolder with a unique filename.
    Returns: (success, relative_web_path, full_disk_path, error_message)
    """
    if not file_obj or file_obj.filename == '':
        return False, None, None, "No file selected."

    if not allowed_file(file_obj.filename):
        return False, None, None, "File type not supported."

    original_filename = secure_filename(file_obj.filename)
    extension = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else 'jpg'
    unique_name = f"{uuid.uuid4().hex[:12]}_{original_filename}"
    
    upload_base = current_app.config['UPLOAD_FOLDER']
    target_dir = os.path.join(upload_base, subfolder)
    os.makedirs(target_dir, exist_ok=True)

    full_disk_path = os.path.join(target_dir, unique_name)
    file_obj.save(full_disk_path)

    relative_web_path = f"uploads/{subfolder}/{unique_name}".replace('\\', '/')
    return True, relative_web_path, full_disk_path, None
