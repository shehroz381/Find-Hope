from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.authentication.decorators import admin_required
from app.models import (
    db, User, PoliceDepartment, PoliceOfficer, MissingPerson, Case,
    CctvCamera, CctvDetection, AiMatchResult, ActivityLog
)
from app.services.report_service import ReportService
from app.services.notification_service import NotificationService, LogService

admin_bp = Blueprint('admin', __name__)

@admin_bp.before_request
@login_required
@admin_required
def enforce_admin():
    pass

@admin_bp.route('/dashboard')
def dashboard():
    stats = ReportService.get_overview_statistics()
    recent_logs = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(8).all()
    recent_detections = CctvDetection.query.order_by(CctvDetection.detection_timestamp.desc()).limit(5).all()
    pending_reports = MissingPerson.query.filter_by(status='Pending').order_by(MissingPerson.created_at.desc()).limit(5).all()

    return render_template(
        'admin/dashboard.html',
        stats=stats,
        recent_logs=recent_logs,
        recent_detections=recent_detections,
        pending_reports=pending_reports
    )

@admin_bp.route('/users', methods=['GET', 'POST'])
def users():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'toggle_status':
            user_id = request.form.get('user_id')
            user = db.session.get(User, int(user_id))
            if user:
                user.is_active = not user.is_active
                db.session.commit()
                flash(f"User {user.full_name} status updated to {'Active' if user.is_active else 'Deactivated'}.", 'info')
        elif action == 'create_user':
            full_name = request.form.get('full_name', '').strip()
            email = request.form.get('email', '').strip().lower()
            phone = request.form.get('phone', '').strip()
            password = request.form.get('password', '')
            role = request.form.get('role', 'user')
            address = request.form.get('address', '').strip()

            if User.query.filter_by(email=email).first():
                flash('User with this email already exists.', 'warning')
            else:
                new_u = User(
                    full_name=full_name,
                    email=email,
                    phone=phone,
                    role=role,
                    address=address,
                    is_active=True
                )
                new_u.set_password(password or 'TempPassword123!')
                db.session.add(new_u)
                db.session.commit()
                flash(f"User {full_name} ({role}) created successfully.", 'success')

    search = request.args.get('search', '').strip()
    role_filter = request.args.get('role', '').strip()
    query = User.query

    if search:
        query = query.filter((User.full_name.ilike(f"%{search}%")) | (User.email.ilike(f"%{search}%")))
    if role_filter:
        query = query.filter(User.role == role_filter)

    all_users = query.order_by(User.created_at.desc()).all()
    return render_template('admin/users.html', users=all_users, search=search, role_filter=role_filter)

@admin_bp.route('/police', methods=['GET', 'POST'])
@admin_bp.route('/police-departments', methods=['GET', 'POST'])
def police_management():
    departments = PoliceDepartment.query.all()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'register_officer':
            full_name = request.form.get('full_name', '').strip()
            email = request.form.get('email', '').strip().lower()
            badge = request.form.get('badge_number', '').strip()
            rank = request.form.get('rank', 'Detective')
            dept_id = request.form.get('department_id')
            station = request.form.get('station_name', '').strip()
            password = request.form.get('password', 'PolicePassword123!')

            if User.query.filter_by(email=email).first():
                flash('Email already registered.', 'warning')
            elif PoliceOfficer.query.filter_by(badge_number=badge).first():
                flash('Badge number already registered.', 'warning')
            else:
                user = User(full_name=full_name, email=email, role='police', is_active=True)
                user.set_password(password)
                db.session.add(user)
                db.session.flush()

                officer = PoliceOfficer(
                    user_id=user.id,
                    badge_number=badge,
                    rank=rank,
                    department_id=dept_id if dept_id else None,
                    station_name=station,
                    is_verified=True
                )
                db.session.add(officer)
                db.session.commit()
                flash(f"Police Officer {full_name} ({badge}) registered successfully.", 'success')

        elif action == 'add_department':
            name = request.form.get('name', '').strip()
            code = request.form.get('department_code', '').strip()
            city = request.form.get('city', '').strip()
            contact = request.form.get('contact_number', '').strip()
            if name and code:
                dept = PoliceDepartment(name=name, department_code=code, city=city, contact_number=contact)
                db.session.add(dept)
                db.session.commit()
                flash(f"Department '{name}' created.", 'success')

    officers = PoliceOfficer.query.all()
    return render_template('admin/police_management.html', officers=officers, departments=departments)

@admin_bp.route('/missing-persons', methods=['GET', 'POST'])
@admin_bp.route('/reports', methods=['GET', 'POST'])
def missing_persons():
    if request.method == 'POST':
        action = request.form.get('action')
        mp_id = request.form.get('mp_id')
        mp = db.session.get(MissingPerson, int(mp_id))
        if mp:
            if action == 'approve':
                mp.status = 'Active'
                if mp.case:
                    mp.case.status = 'Active'
                db.session.commit()
                NotificationService.send_notification(
                    user_id=mp.reporter_id,
                    title="Missing Person Report Approved",
                    message=f"Report for {mp.full_name} (Case #{mp.case_number}) has been approved and moved to active investigation.",
                    notif_type='status_change'
                )
                NotificationService.notify_police_officers(
                    title="Case Approved for Investigation",
                    message=f"Case #{mp.case_number} ({mp.full_name}) is now Active for CCTV monitoring.",
                    notif_type='alert'
                )
                flash(f"Report for {mp.full_name} approved.", 'success')
            elif action == 'reject':
                reason = request.form.get('reject_reason', 'Report rejected by administrator.')
                mp.status = 'Rejected'
                if mp.case:
                    mp.case.status = 'Rejected'
                db.session.commit()
                NotificationService.send_notification(
                    user_id=mp.reporter_id,
                    title="Report Update",
                    message=f"Report for {mp.full_name} could not be approved: {reason}",
                    notif_type='status_change'
                )
                flash(f"Report for {mp.full_name} rejected.", 'info')

    status_filter = request.args.get('status', '').strip()
    query = MissingPerson.query
    if status_filter:
        query = query.filter(MissingPerson.status == status_filter)

    records = query.order_by(MissingPerson.created_at.desc()).all()
    return render_template('admin/missing_persons.html', records=records, status_filter=status_filter)

@admin_bp.route('/cctv', methods=['GET', 'POST'])
@admin_bp.route('/cameras', methods=['GET', 'POST'])
def cctv_management():
    departments = PoliceDepartment.query.all()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add_camera':
            code = request.form.get('camera_code', '').strip()
            name = request.form.get('camera_name', '').strip()
            loc = request.form.get('location_name', '').strip()
            rtsp = request.form.get('rtsp_url', '').strip()
            dept_id = request.form.get('department_id')

            if CctvCamera.query.filter_by(camera_code=code).first():
                flash('Camera code already exists.', 'warning')
            else:
                cam = CctvCamera(
                    camera_code=code,
                    camera_name=name,
                    location_name=loc,
                    rtsp_url=rtsp,
                    department_id=dept_id if dept_id else None,
                    status='Online',
                    is_active=True
                )
                db.session.add(cam)
                db.session.commit()
                flash(f"Camera {name} ({code}) added.", 'success')
        elif action == 'delete_camera':
            cam_id = request.form.get('camera_id')
            cam = db.session.get(CctvCamera, int(cam_id))
            if cam:
                db.session.delete(cam)
                db.session.commit()
                flash(f"Camera {cam.camera_code} removed.", 'info')

    cameras = CctvCamera.query.all()
    return render_template('admin/cctv_management.html', cameras=cameras, departments=departments)

@admin_bp.route('/monitoring')
@admin_bp.route('/activity-logs')
def system_monitoring():
    logs = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(100).all()
    detections = CctvDetection.query.order_by(CctvDetection.detection_timestamp.desc()).limit(50).all()
    matches = AiMatchResult.query.order_by(AiMatchResult.created_at.desc()).limit(50).all()
    return render_template('admin/system_monitoring.html', logs=logs, detections=detections, matches=matches)

@admin_bp.route('/analytics')
def analytics():
    stats = ReportService.get_overview_statistics()
    area_stats = ReportService.get_area_wise_statistics()
    gender_stats = ReportService.get_gender_statistics()
    monthly_stats = ReportService.get_monthly_statistics()
    cctv_stats = ReportService.get_cctv_statistics()

    return render_template(
        'admin/analytics.html',
        stats=stats,
        area_stats=area_stats,
        gender_stats=gender_stats,
        monthly_stats=monthly_stats,
        cctv_stats=cctv_stats
    )
