from functools import wraps
from flask import redirect, url_for, flash, request, jsonify, abort
from flask_login import current_user

def role_required(*roles):
    """
    Decorator to restrict route access by role(s).
    Supports both HTML template redirects and JSON API responses.
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                if request.is_json or request.path.startswith('/api/'):
                    return jsonify({'success': False, 'message': 'Authentication required.'}), 401
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('auth.login', next=request.url))

            if current_user.role not in roles:
                if request.is_json or request.path.startswith('/api/'):
                    return jsonify({'success': False, 'message': 'Access forbidden: Insufficient permissions.'}), 403
                flash('You do not have permission to view that page.', 'danger')
                if current_user.role == 'admin':
                    return redirect(url_for('admin.dashboard'))
                elif current_user.role == 'police':
                    return redirect(url_for('police.dashboard'))
                return redirect(url_for('user.dashboard'))

            return f(*args, **kwargs)
        return decorated_function
    return decorator

def admin_required(f):
    return role_required('admin')(f)

def police_required(f):
    return role_required('police', 'admin')(f)

def user_required(f):
    return role_required('user', 'police', 'admin')(f)
