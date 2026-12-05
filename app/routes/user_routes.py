from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import db, MissingPerson, Case, CaseUpdate, Notification, AiMatchResult
from app.services.case_service import CaseService
from app.services.notification_service import LogService
from app.utils.file_helpers import save_uploaded_media

user_bp = Blueprint('user', __name__)

@user_bp.before_request
@login_required
def check_user_access():
    pass

@user_bp.route('/dashboard')
def dashboard():
    # User's missing person reports
    reports = MissingPerson.query.filter_by(reporter_id=current_user.id).order_by(MissingPerson.created_at.desc()).all()
    report_ids = [r.id for r in reports]

    total_reports = len(reports)
    active_cases = sum(1 for r in reports if r.status in ('Approved', 'Active', 'Under Investigation'))
    closed_cases = sum(1 for r in reports if r.status in ('Found', 'Closed'))

    # CCTV Alerts linked to user's reported cases
    cctv_alerts = []
    if report_ids:
        raw_alerts = AiMatchResult.query.filter(
            AiMatchResult.missing_person_id.in_(report_ids),
            AiMatchResult.verification_status.in_(['Possible Match', 'Under Police Verification', 'Verified Match'])
        ).order_by(AiMatchResult.created_at.desc()).limit(5).all()
        cctv_alerts = [a.to_dict() for a in raw_alerts]

    # User notifications
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(8).all()

    return render_template(
        'user/dashboard.html',
        total_reports=total_reports,
        active_cases=active_cases,
        closed_cases=closed_cases,
        reports=reports[:5],
        cctv_alerts=cctv_alerts,
        notifications=notifications
    )

@user_bp.route('/my-reports')
@user_bp.route('/cases')
def my_reports():
    reports = MissingPerson.query.filter_by(reporter_id=current_user.id).order_by(MissingPerson.created_at.desc()).all()
    return render_template('user/my_reports.html', reports=reports)

@user_bp.route('/report-missing', methods=['GET', 'POST'])
@user_bp.route('/report', methods=['GET', 'POST'])
def report_missing():
    if request.method == 'POST':
        photo_file = request.files.get('photograph')
        if not photo_file or photo_file.filename == '':
            flash('Please upload a clear photograph of the missing person.', 'danger')
            return render_template('user/report_missing.html')

        success, web_path, disk_path, err = save_uploaded_media(photo_file, subfolder='missing_persons')
        if not success:
            flash(f"Image upload error: {err}", 'danger')
            return render_template('user/report_missing.html')

        form_data = {
            'full_name': request.form.get('full_name', '').strip(),
            'age': request.form.get('age', '').strip(),
            'gender': request.form.get('gender', 'Other'),
            'height': request.form.get('height', '').strip(),
            'weight': request.form.get('weight', '').strip(),
            'blood_group': request.form.get('blood_group', '').strip(),
            'physical_appearance': request.form.get('physical_appearance', '').strip(),
            'identification_marks': request.form.get('identification_marks', '').strip(),
            'last_seen_location': request.form.get('last_seen_location', '').strip(),
            'last_seen_date': request.form.get('last_seen_date', '').strip(),
            'last_seen_time': request.form.get('last_seen_time', '').strip(),
            'clothing_description': request.form.get('clothing_description', '').strip(),
            'additional_information': request.form.get('additional_information', '').strip(),
            'relationship': request.form.get('relationship', '').strip(),
        }

        # Validation
        if not form_data['full_name'] or not form_data['age'] or not form_data['last_seen_location'] or not form_data['last_seen_date']:
            flash('Please fill in all mandatory fields.', 'danger')
            return render_template('user/report_missing.html')

        try:
            mp, case = CaseService.register_missing_person(
                reporter_id=current_user.id,
                data=form_data,
                photo_web_path=web_path,
                photo_disk_path=disk_path,
                ip_address=request.remote_addr
            )
            flash(f"Missing person report for {mp.full_name} submitted successfully! Case Number: {mp.case_number}", 'success')
            return redirect(url_for('user.track_case', case_number=mp.case_number))
        except Exception as e:
            db.session.rollback()
            flash(f"Error filing report: {str(e)}", 'danger')

    return render_template('user/report_missing.html')

@user_bp.route('/track-case')
def track_case():
    case_query = request.args.get('case_number', '').strip()
    case_record = None
    updates = []
    matches = []

    if case_query:
        # Search by Case Number or ID
        mp = MissingPerson.query.filter(
            (MissingPerson.case_number.ilike(f"%{case_query}%")) |
            (MissingPerson.full_name.ilike(f"%{case_query}%"))
        ).first()

        if mp:
            case_record = mp.case
            if case_record:
                updates = CaseUpdate.query.filter_by(case_id=case_record.id, is_public=True).order_by(CaseUpdate.created_at.desc()).all()
                matches = [
                    m.to_dict() for m in AiMatchResult.query.filter_by(missing_person_id=mp.id).order_by(AiMatchResult.created_at.desc()).all()
                ]
        else:
            flash(f"No case found matching '{case_query}'.", 'warning')

    return render_template('user/track_case.html', case_query=case_query, mp=mp if case_query and 'mp' in locals() else None, case=case_record, updates=updates, matches=matches)

@user_bp.route('/notifications')
def notifications():
    notifs = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).all()
    # Mark as read
    for n in notifs:
        n.is_read = True
    db.session.commit()
    return render_template('user/notifications.html', notifications=notifs)

@user_bp.route('/profile', methods=['GET', 'POST'])
def profile():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'update_info':
            current_user.full_name = request.form.get('full_name', current_user.full_name).strip()
            current_user.phone = request.form.get('phone', current_user.phone).strip()
            current_user.address = request.form.get('address', current_user.address).strip()
            db.session.commit()
            flash('Profile information updated successfully.', 'success')
        elif action == 'change_password':
            current_password = request.form.get('current_password', '')
            new_password = request.form.get('new_password', '')
            confirm_password = request.form.get('confirm_password', '')

            if not current_user.check_password(current_password):
                flash('Current password is incorrect.', 'danger')
            elif new_password != confirm_password:
                flash('New passwords do not match.', 'danger')
            elif len(new_password) < 6:
                flash('New password must be at least 6 characters.', 'danger')
            else:
                current_user.set_password(new_password)
                db.session.commit()
                flash('Password changed successfully.', 'success')

    return render_template('user/profile.html')
