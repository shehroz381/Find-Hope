import os
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user
from app.authentication.decorators import police_required
from app.models import (
    db, MissingPerson, Case, CaseAssignment, CaseUpdate, InvestigationNote,
    CctvCamera, CctvDetection, AiMatchResult, FaceEmbedding, PoliceOfficer
)
from app.services.case_service import CaseService
from app.services.notification_service import NotificationService, LogService
from app.services.report_service import ReportService
from app.utils.file_helpers import save_uploaded_media
from app.ai.face_detection import FaceDetector
from app.ai.face_recognition import FaceFeatureExtractor
from app.ai.face_matching import FaceMatcher
from app.cctv.video_processing import VideoProcessor
from app.cctv.camera_stream import CameraStreamManager

police_bp = Blueprint('police', __name__)

@police_bp.before_request
@login_required
@police_required
def enforce_police():
    pass

@police_bp.route('/dashboard')
def dashboard():
    stats = ReportService.get_overview_statistics()
    recent_cases = Case.query.order_by(Case.created_at.desc()).limit(5).all()
    recent_alerts = [
        a.to_dict() for a in AiMatchResult.query.order_by(AiMatchResult.created_at.desc()).limit(6).all()
    ]
    recent_detections = CctvDetection.query.order_by(CctvDetection.detection_timestamp.desc()).limit(5).all()
    # Select first network CCTV camera (never lock the officer's local laptop webcam on dashboard)
    primary_camera = CctvCamera.query.filter(
        CctvCamera.camera_code != 'CAM-LAPTOP-01',
        CctvCamera.rtsp_url != '0'
    ).order_by(CctvCamera.id.asc()).first() or CctvCamera.query.order_by(CctvCamera.id.asc()).first()

    return render_template(
        'police/dashboard.html',
        stats=stats,
        recent_cases=recent_cases,
        recent_alerts=recent_alerts,
        recent_detections=recent_detections,
        primary_camera=primary_camera
    )

@police_bp.route('/cases')
def cases():
    status_filter = request.args.get('status', '').strip()
    search_query = request.args.get('search', '').strip()

    query = Case.query.join(MissingPerson)

    if status_filter:
        query = query.filter(Case.status == status_filter)
    if search_query:
        query = query.filter(
            (Case.case_number.ilike(f"%{search_query}%")) |
            (MissingPerson.full_name.ilike(f"%{search_query}%")) |
            (MissingPerson.last_seen_location.ilike(f"%{search_query}%"))
        )

    all_cases = query.order_by(Case.created_at.desc()).all()
    officers = PoliceOfficer.query.all()

    return render_template('police/cases.html', cases=all_cases, officers=officers, status_filter=status_filter, search_query=search_query)

@police_bp.route('/cases/<int:case_id>', methods=['GET', 'POST'])
def case_detail(case_id):
    case = Case.query.get_or_404(case_id)
    officer_profile = current_user.police_profile

    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add_note':
            title = request.form.get('note_title', 'Investigation Note').strip()
            content = request.form.get('note_content', '').strip()
            is_confidential = bool(request.form.get('is_confidential'))
            if content and officer_profile:
                note = InvestigationNote(
                    case_id=case.id,
                    officer_id=officer_profile.id,
                    note_title=title,
                    note_content=content,
                    is_confidential=is_confidential
                )
                db.session.add(note)
                db.session.commit()
                flash('Investigation note saved.', 'success')
        elif action == 'add_update':
            title = request.form.get('update_title', 'Case Progress Update').strip()
            desc = request.form.get('update_description', '').strip()
            is_pub = bool(request.form.get('is_public'))
            if desc:
                up = CaseUpdate(
                    case_id=case.id,
                    updated_by=current_user.id,
                    title=title,
                    description=desc,
                    is_public=is_pub
                )
                db.session.add(up)
                db.session.commit()

                # Notify reporter
                if is_pub and case.missing_person and case.missing_person.reporter_id:
                    NotificationService.send_notification(
                        user_id=case.missing_person.reporter_id,
                        title=f"Investigation Update: {case.case_number}",
                        message=f"{title}: {desc}",
                        notif_type='case_update',
                        link_url=f"/user/track-case?case_number={case.case_number}"
                    )
                flash('Case update published.', 'success')
        elif action == 'change_status':
            new_status = request.form.get('status')
            if new_status:
                case.status = new_status
                if case.missing_person:
                    case.missing_person.status = new_status
                if new_status in ('Resolved', 'Closed'):
                    from datetime import datetime
                    case.resolved_at = datetime.utcnow()
                    case.resolution_summary = request.form.get('resolution_summary', 'Case resolved by police investigation.')

                db.session.commit()

                # Notify reporter
                if case.missing_person and case.missing_person.reporter_id:
                    NotificationService.send_notification(
                        user_id=case.missing_person.reporter_id,
                        title=f"Case Status Changed: {case.case_number}",
                        message=f"Status updated to '{new_status}'.",
                        notif_type='status_change',
                        link_url=f"/user/track-case?case_number={case.case_number}"
                    )
                flash(f"Case status changed to {new_status}.", 'success')

    matches = [
        m.to_dict() for m in AiMatchResult.query.filter_by(case_id=case.id).order_by(AiMatchResult.similarity_score.desc()).all()
    ]
    notes = InvestigationNote.query.filter_by(case_id=case.id).order_by(InvestigationNote.created_at.desc()).all()
    updates = CaseUpdate.query.filter_by(case_id=case.id).order_by(CaseUpdate.created_at.desc()).all()

    return render_template('police/case_detail.html', case=case, matches=matches, notes=notes, updates=updates)

@police_bp.route('/ai-alerts')
def ai_alerts():
    status_filter = request.args.get('status', '').strip()
    query = AiMatchResult.query.order_by(AiMatchResult.created_at.desc())
    if status_filter:
        query = query.filter(AiMatchResult.verification_status == status_filter)

    alerts = [a.to_dict() for a in query.all()]
    return render_template('police/ai_alerts.html', alerts=alerts, status_filter=status_filter)

@police_bp.route('/found-person', methods=['GET', 'POST'])
def found_person():
    matches = []
    uploaded_photo = None
    if request.method == 'POST':
        photo = request.files.get('found_photo')
        if not photo or photo.filename == '':
            flash('Please upload a clear photograph of the found individual.', 'warning')
            return render_template('police/found_person.html', matches=matches)

        success, web_path, disk_path, err = save_uploaded_media(photo, subfolder='found_persons')
        if not success:
            flash(f"Upload error: {err}", 'danger')
            return render_template('police/found_person.html', matches=matches)

        uploaded_photo = web_path
        detector = FaceDetector()
        extractor = FaceFeatureExtractor()
        threshold = max(0.60, float(current_app.config.get('AI_SIMILARITY_THRESHOLD', 0.60)))
        matcher = FaceMatcher(threshold=threshold)

        try:
            # Strictly detect human face first (never match on clothing/background alone)
            details = detector.detect_primary_face_details(disk_path)
            if details is None or details.get('crop') is None:
                flash("No clear human face detected in the uploaded image. Facial recognition requires a visible face.", 'warning')
                return render_template('police/found_person.html', matches=matches, uploaded_photo=uploaded_photo)

            query_vector = extractor.extract_embedding(details['crop'])
            query_sface_vec = None
            if details.get('aligned_112') is not None:
                query_sface_vec = extractor.extract_sface_embedding(details['aligned_112'])

            # Query all stored missing person embeddings
            embeddings = FaceEmbedding.query.filter_by(source_type='missing_person').all()
            candidate_records = FaceMatcher.build_candidate_records(embeddings)

            matches = matcher.find_matches_in_database(
                query_vector,
                candidate_records,
                top_k=6,
                query_landmark_ratios=details.get('landmark_ratios'),
                query_sface_vector=query_sface_vec,
                query_is_neural=bool(details.get('is_neural_face')),
                extractor=extractor,
                detector=detector,
            )
            if not matches:
                flash(f"AI analysis complete: No facial matches found >= {int(round(threshold * 100))}% confidence threshold.", 'info')
            else:
                flash(f"AI analysis complete: {len(matches)} potential facial match(es) detected!", 'success')
        except Exception as e:
            flash(f"AI Matching Exception: {str(e)}", 'danger')

    return render_template('police/found_person.html', matches=matches, uploaded_photo=uploaded_photo)

@police_bp.route('/cctv-monitor')
def cctv_monitor():
    cameras = CctvCamera.query.order_by(CctvCamera.id.asc()).all()
    detections = CctvDetection.query.order_by(CctvDetection.detection_timestamp.desc()).limit(15).all()
    default_network_camera = next(
        (c for c in cameras if c.camera_code != 'CAM-LAPTOP-01' and str(c.rtsp_url or '').strip() not in ('0', 'webcam')),
        cameras[0] if cameras else None
    )
    return render_template(
        'police/cctv_monitor.html',
        cameras=cameras,
        detections=detections,
        default_network_camera=default_network_camera
    )

@police_bp.route('/reports')
def reports():
    stats = ReportService.get_overview_statistics()
    area_stats = ReportService.get_area_wise_statistics()
    gender_stats = ReportService.get_gender_statistics()
    monthly_stats = ReportService.get_monthly_statistics()
    cctv_stats = ReportService.get_cctv_statistics()

    return render_template(
        'police/reports.html',
        stats=stats,
        area_stats=area_stats,
        gender_stats=gender_stats,
        monthly_stats=monthly_stats,
        cctv_stats=cctv_stats
    )
