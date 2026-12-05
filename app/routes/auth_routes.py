from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from app.models import db, User
from app.services.notification_service import LogService, NotificationService

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin.dashboard'))
        elif current_user.role == 'police':
            return redirect(url_for('police.dashboard'))
        return redirect(url_for('user.dashboard'))

    if request.method == 'POST':
        identifier = (request.form.get('identifier') or request.form.get('email') or '').strip()
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))

        user = User.query.filter((User.email == identifier) | (User.phone == identifier)).first()

        if user and user.check_password(password):
            if not user.is_active:
                flash('Your account has been deactivated. Please contact support.', 'danger')
                return render_template('login.html')

            login_user(user, remember=remember)
            LogService.log_activity(
                user_id=user.id,
                action='USER_LOGIN',
                details=f"Successful login as {user.role}",
                ip_address=request.remote_addr
            )

            next_page = request.args.get('next')
            if next_page and next_page.startswith('/'):
                return redirect(next_page)

            if user.role == 'admin':
                return redirect(url_for('admin.dashboard'))
            elif user.role == 'police':
                return redirect(url_for('police.dashboard'))
            return redirect(url_for('user.dashboard'))
        else:
            flash('Invalid email/phone or password. Please try again.', 'danger')

    return render_template('login.html')

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('user.dashboard'))

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip().lower()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        address = request.form.get('address', '').strip()

        # Validation
        if not full_name or not email or not password:
            flash('Please fill in all required fields.', 'danger')
            return render_template('register.html')

        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')

        if len(password) < 6:
            flash('Password must be at least 6 characters long.', 'danger')
            return render_template('register.html')

        if User.query.filter_by(email=email).first():
            flash('An account with this email already exists.', 'warning')
            return render_template('register.html')

        # Public users always register as 'user' role
        new_user = User(
            full_name=full_name,
            email=email,
            phone=phone,
            address=address,
            role='user',
            is_active=True
        )
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        # Welcome notification
        NotificationService.send_notification(
            user_id=new_user.id,
            title="Welcome to Find Hope",
            message="Your account has been created. You can now register missing person reports and monitor investigation updates.",
            notif_type='system'
        )

        LogService.log_activity(
            user_id=new_user.id,
            action='USER_REGISTRATION',
            details=f"General user registered: {email}",
            ip_address=request.remote_addr
        )

        flash('Registration successful! You may now log in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('register.html')

@auth_bp.route('/logout')
@login_required
def logout():
    LogService.log_activity(
        user_id=current_user.id,
        action='USER_LOGOUT',
        details="User logged out",
        ip_address=request.remote_addr
    )
    logout_user()
    flash('You have been securely logged out.', 'info')
    return redirect(url_for('auth.login'))

@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        user = User.query.filter_by(email=email).first()
        if user:
            flash('If an account matches that email, a password reset link has been dispatched.', 'info')
        else:
            flash('If an account matches that email, a password reset link has been dispatched.', 'info')
        return redirect(url_for('auth.login'))
    return render_template('forgot_password.html')
