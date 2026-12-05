import os
from datetime import datetime
from flask import Blueprint, request, jsonify, current_app, Response
from flask_login import current_user, login_user, logout_user, login_required
from app.models import (
    db, User, MissingPerson, MissingPersonImage, Case, CaseAssignment,
    CaseUpdate, FaceEmbedding, CctvCamera, CctvDetection, AiMatchResult,
    Notification, InvestigationNote, ActivityLog, PoliceOfficer
)
from app.services.case_service import CaseService
from app.services.report_service import ReportService
from app.services.notification_service import NotificationService, LogService
from app.utils.file_helpers import save_uploaded_media
from app.ai.face_detection import FaceDetector
from app.ai.face_recognition import FaceFeatureExtractor
from app.ai.face_matching import FaceMatcher
from app.cctv.video_processing import VideoProcessor
from app.cctv.camera_stream import CameraStreamManager

api_bp = Blueprint('api', __name__)
stream_manager = CameraStreamManager()

# =====================================================================
# Authentication Endpoints
# =====================================================================

@api_bp.route('/register', methods=['POST'])
def api_register():
    data = request.get_json() or request.form
    full_name = data.get('full_name', '').strip()
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    phone = data.get('phone', '').strip()
    address = data.get('address', '').strip()

    if not full_name or not email or not password:
        return jsonify({'success': False, 'message': 'Missing required fields.'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'success': False, 'message': 'Email already registered.'}), 409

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

    return jsonify({
        'success': True,
        'message': 'User registered successfully.',
        'user': new_user.to_dict()
    }), 201

@api_bp.route('/login', methods=['POST'])
def api_login():
    data = request.get_json() or request.form
    identifier = data.get('identifier', '').strip()
    password = data.get('password', '')

    user = User.query.filter((User.email == identifier) | (User.phone == identifier)).first()
    if user and user.check_password(password):
        if not user.is_active:
            return jsonify({'success': False, 'message': 'Account is inactive.'}), 403

        login_user(user)
        LogService.log_activity(user.id, 'API_LOGIN', ip_address=request.remote_addr)
        return jsonify({
            'success': True,
            'message': 'Login successful.',
            'user': user.to_dict()
        })

    return jsonify({'success': False, 'message': 'Invalid credentials.'}), 401

@api_bp.route('/logout', methods=['POST'])
@login_required
def api_logout():
    logout_user()
    return jsonify({'success': True, 'message': 'Logged out.'})

@api_bp.route('/profile', methods=['GET', 'PUT'])
@login_required
def api_profile():
    if request.method == 'GET':
        return jsonify({'success': True, 'profile': current_user.to_dict()})

    data = request.get_json() or {}
    if 'full_name' in data:
        current_user.full_name = data['full_name'].strip()
    if 'phone' in data:
        current_user.phone = data['phone'].strip()
    if 'address' in data:
        current_user.address = data['address'].strip()
    if 'password' in data and data['password']:
        current_user.set_password(data['password'])

    db.session.commit()
    return jsonify({'success': True, 'message': 'Profile updated.', 'profile': current_user.to_dict()})

# =====================================================================
# Missing Person Endpoints
# =====================================================================

@api_bp.route('/missing-persons', methods=['GET', 'POST'])
def api_missing_persons():
    if request.method == 'GET':
        status = request.args.get('status')
        query = MissingPerson.query
        if status:
            query = query.filter_by(status=status)
        results = [mp.to_dict() for mp in query.order_by(MissingPerson.created_at.desc()).all()]
        return jsonify({'success': True, 'count': len(results), 'data': results})

    # POST (create)
    if not current_user.is_authenticated:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401

    photo = request.files.get('photograph')
    if not photo:
        return jsonify({'success': False, 'message': 'Photograph is required.'}), 400

    success, web_path, disk_path, err = save_uploaded_media(photo, subfolder='missing_persons')
    if not success:
        return jsonify({'success': False, 'message': err}), 400

    form_data = request.form.to_dict()
    mp, case = CaseService.register_missing_person(
        reporter_id=current_user.id,
        data=form_data,
        photo_web_path=web_path,
        photo_disk_path=disk_path,
        ip_address=request.remote_addr
    )

    return jsonify({
        'success': True,
        'message': 'Missing person report registered.',
        'missing_person': mp.to_dict(),
        'case': case.to_dict()
    }), 201

@api_bp.route('/missing-persons/<int:mp_id>', methods=['GET', 'PUT', 'DELETE'])
def api_missing_person_detail(mp_id):
    mp = MissingPerson.query.get_or_404(mp_id)

    if request.method == 'GET':
        return jsonify({'success': True, 'data': mp.to_dict()})

    if not current_user.is_authenticated:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401

    if request.method == 'PUT':
        if current_user.role not in ('admin', 'police') and mp.reporter_id != current_user.id:
            return jsonify({'success': False, 'message': 'Unauthorized.'}), 403

        data = request.get_json() or request.form
        for field in ['full_name', 'age', 'height', 'weight', 'blood_group', 'physical_appearance', 'identification_marks', 'last_seen_location', 'clothing_description', 'additional_information']:
            if field in data:
                setattr(mp, field, data[field])

        if 'status' in data and current_user.role in ('admin', 'police'):
            mp.status = data['status']
            if mp.case:
                mp.case.status = data['status']

        db.session.commit()
        return jsonify({'success': True, 'message': 'Record updated.', 'data': mp.to_dict()})

    if request.method == 'DELETE':
        if current_user.role != 'admin':
            return jsonify({'success': False, 'message': 'Admin rights required.'}), 403
        db.session.delete(mp)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Record deleted.'})

# =====================================================================
# AI Face Recognition Endpoints
# =====================================================================

@api_bp.route('/face-recognition/upload', methods=['POST'])
def api_face_upload():
    """
    Uploads an image, validates it, detects faces and extracts embedding.
    """
    file_obj = request.files.get('image')
    if not file_obj:
        return jsonify({'success': False, 'message': 'No image file provided.'}), 400

    success, web_path, disk_path, err = save_uploaded_media(file_obj, subfolder='found_persons')
    if not success:
        return jsonify({'success': False, 'message': err}), 400

    detector = FaceDetector()
    extractor = FaceFeatureExtractor()

    faces = detector.detect_faces(disk_path)
    if not faces:
        return jsonify({
            'success': False,
            'message': 'No human face detected in the image.',
            'image_path': web_path
        }), 422

    crop_img, box = detector.crop_primary_face(disk_path)
    embedding = extractor.extract_embedding(crop_img if crop_img is not None else disk_path)

    return jsonify({
        'success': True,
        'image_path': web_path,
        'detected_faces_count': len(faces),
        'primary_box': box,
        'embedding_dim': len(embedding)
    })

@api_bp.route('/face-recognition/match', methods=['POST'])
def api_face_match():
    """
    Compares uploaded face or embedding against registered missing person database.
    """
    file_obj = request.files.get('image')
    threshold = max(0.60, float(request.form.get('threshold', current_app.config.get('AI_SIMILARITY_THRESHOLD', 0.60))))

    if not file_obj:
        return jsonify({'success': False, 'message': 'Image required for matching.'}), 400

    success, web_path, disk_path, err = save_uploaded_media(file_obj, subfolder='found_persons')
    if not success:
        return jsonify({'success': False, 'message': err}), 400

    detector = FaceDetector()
    extractor = FaceFeatureExtractor()
    matcher = FaceMatcher(threshold=threshold)

    details = detector.detect_primary_face_details(disk_path)
    if details is None or details.get('crop') is None:
        return jsonify({'success': False, 'message': 'No face found in uploaded image.'}), 422

    query_vec = extractor.extract_embedding(details['crop'])
    query_sface_vec = None
    if details.get('aligned_112') is not None:
        query_sface_vec = extractor.extract_sface_embedding(details['aligned_112'])

    embeddings = FaceEmbedding.query.filter_by(source_type='missing_person').all()
    candidate_records = FaceMatcher.build_candidate_records(embeddings)

    matches = matcher.find_matches_in_database(
        query_vec,
        candidate_records,
        top_k=5,
        query_landmark_ratios=details.get('landmark_ratios'),
        query_sface_vector=query_sface_vec,
        query_is_neural=bool(details.get('is_neural_face')),
        extractor=extractor,
        detector=detector,
    )

    return jsonify({
        'success': True,
        'query_image': web_path,
        'threshold_used': threshold,
        'match_count': len(matches),
        'matches': matches
    })

@api_bp.route('/face-recognition/results', methods=['GET'])
def api_face_results():
    results = AiMatchResult.query.order_by(AiMatchResult.created_at.desc()).all()
    return jsonify({
        'success': True,
        'count': len(results),
        'results': [r.to_dict() for r in results]
    })

# =====================================================================
# CCTV Management Endpoints
# =====================================================================

@api_bp.route('/cctv/cameras', methods=['GET', 'POST'])
def api_cctv_cameras():
    if request.method == 'GET':
        cams = CctvCamera.query.order_by(CctvCamera.id.asc()).all()
        return jsonify({'success': True, 'cameras': [c.to_dict() for c in cams]})

    if not current_user.is_authenticated or current_user.role != 'admin':
        return jsonify({'success': False, 'message': 'Admin rights required.'}), 403

    data = request.get_json() or request.form
    cam = CctvCamera(
        camera_code=data.get('camera_code'),
        camera_name=data.get('camera_name'),
        location_name=data.get('location_name'),
        rtsp_url=data.get('rtsp_url'),
        fps=int(data.get('fps', 25)),
        resolution=data.get('resolution', '1920x1080'),
        department_id=data.get('department_id') or None,
        status='Online'
    )
    db.session.add(cam)
    db.session.commit()
    return jsonify({'success': True, 'camera': cam.to_dict()}), 201

@api_bp.route('/cctv/cameras/<int:cam_id>', methods=['PUT', 'DELETE'])
@login_required
def api_cctv_camera_detail(cam_id):
    if current_user.role != 'admin':
        return jsonify({'success': False, 'message': 'Admin rights required.'}), 403

    cam = CctvCamera.query.get_or_404(cam_id)
    if request.method == 'DELETE':
        db.session.delete(cam)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Camera removed.'})

    data = request.get_json() or request.form
    for f in ['camera_name', 'location_name', 'rtsp_url', 'status', 'is_active']:
        if f in data:
            setattr(cam, f, data[f])
    db.session.commit()
    return jsonify({'success': True, 'camera': cam.to_dict()})

@api_bp.route('/cctv/start-monitoring', methods=['POST'])
@login_required
def api_start_monitoring():
    if current_user.role not in ('police', 'admin'):
        return jsonify({'success': False, 'message': 'Police authorization required.'}), 403

    data = request.get_json() or request.form
    cam_id = data.get('camera_id')
    camera = CctvCamera.query.get_or_404(cam_id)

    from app.routes.cctv_routes import _build_active_candidates, make_candidates_loader, make_detection_callback

    app_obj = current_app._get_current_object()
    candidates = _build_active_candidates(include_pending=True)
    loader = make_candidates_loader(app_obj, include_pending=True)
    on_detect = make_detection_callback(app_obj)

    success, msg = stream_manager.start_monitoring(
        camera,
        candidates,
        on_detection_callback=on_detect,
        manual=True,
        candidates_loader=loader,
    )
    camera.status = 'Monitoring'
    db.session.commit()
    return jsonify({'success': success, 'message': msg})

@api_bp.route('/cctv/stop-monitoring', methods=['POST'])
@login_required
def api_stop_monitoring():
    if current_user.role not in ('police', 'admin'):
        return jsonify({'success': False, 'message': 'Police authorization required.'}), 403

    data = request.get_json() or request.form
    cam_id = data.get('camera_id')
    camera = db.session.get(CctvCamera, int(cam_id)) if cam_id else None
    if camera:
        stream_manager.stop_monitoring(camera.id)
        camera.status = 'Online'
        db.session.commit()
    return jsonify({'success': True, 'message': 'Monitoring stopped.'})

@api_bp.route('/cctv/upload-video', methods=['POST'])
@login_required
def api_upload_video():
    if current_user.role not in ('police', 'admin'):
        return jsonify({'success': False, 'message': 'Unauthorized.'}), 403

    video_file = request.files.get('video')
    location_name = request.form.get('location', 'Surveillance Area').strip()
    camera_id = request.form.get('camera_id') or None

    if not video_file:
        return jsonify({'success': False, 'message': 'Video file is required.'}), 400

    success, web_path, disk_path, err = save_uploaded_media(video_file, subfolder='cctv_frames')
    if not success:
        return jsonify({'success': False, 'message': err}), 400

    # Build active candidate list (including newly reported Pending and Approved/Active cases)
    from app.routes.cctv_routes import _build_active_candidates
    candidates = _build_active_candidates(include_pending=True)

    threshold = max(0.60, float(current_app.config.get('AI_SIMILARITY_THRESHOLD', 0.60)))
    proc = VideoProcessor(
        sample_interval=current_app.config.get('CCTV_FRAME_SAMPLE_RATE', 10),
        similarity_threshold=threshold
    )
    res = proc.process_video_file(
        video_path=disk_path,
        location_name=location_name,
        candidate_records=candidates,
        output_dir=current_app.config['UPLOAD_FOLDER'],
        camera_id=camera_id
    )

    # Persist detections in database
    created_detections = []
    for d in res['detections']:
        det = CctvDetection(
            camera_id=d['camera_id'],
            video_source_type='Recorded_Video',
            frame_path=d['frame_path'],
            crop_face_path=d['crop_face_path'],
            location=d['location'],
            detection_timestamp=d['detection_timestamp'],
            detected_faces_count=d['detected_faces_count']
        )
        db.session.add(det)
        db.session.flush()

        for m in d['matches']:
            match_entry = AiMatchResult(
                detection_id=det.id,
                missing_person_id=m['missing_person_id'],
                case_id=m.get('case_id'),
                similarity_score=m['similarity_score'],
                distance_metric=m.get('distance_metric', 'cosine'),
                distance_value=m.get('distance_value', 0.1),
                verification_status='Possible Match'
            )
            db.session.add(match_entry)

        created_detections.append(det.to_dict())

    db.session.commit()

    if created_detections:
        NotificationService.notify_police_officers(
            title="Video Analysis: Potential Matches Found",
            message=f"Recorded video from {location_name} yielded {len(created_detections)} AI face match alert(s).",
            notif_type='match_found',
            link_url="/police/ai-alerts"
        )

    return jsonify({
        'success': True,
        'message': f"Video processed successfully: {res['processed_frames']} frames analyzed.",
        'total_frames': res['total_frames'],
        'processed_frames': res['processed_frames'],
        'duration_sec': res['duration_sec'],
        'detections_found': len(created_detections),
        'detections': created_detections
    })

@api_bp.route('/cctv/scan-webcam-frame', methods=['POST'])
def api_scan_webcam():
    from app.routes.cctv_routes import handle_webcam_scan
    data = request.get_json() or {}
    image_b64 = data.get('image')
    location = data.get('location', 'Laptop Built-in Camera')
    camera_id = data.get('camera_id')
    res_data, status_code = handle_webcam_scan(image_b64, location, camera_id)
    return jsonify(res_data), status_code

@api_bp.route('/cctv/detections', methods=['GET'])
def api_cctv_detections():
    detections = CctvDetection.query.order_by(CctvDetection.detection_timestamp.desc()).limit(100).all()
    return jsonify({
        'success': True,
        'count': len(detections),
        'detections': [d.to_dict() for d in detections]
    })

# =====================================================================
# Police Management Endpoints
# =====================================================================

@api_bp.route('/police/cases', methods=['GET'])
@login_required
def api_police_cases():
    if current_user.role not in ('police', 'admin'):
        return jsonify({'success': False, 'message': 'Unauthorized.'}), 403

    cases = Case.query.order_by(Case.created_at.desc()).all()
    return jsonify({
        'success': True,
        'count': len(cases),
        'cases': [c.to_dict() for c in cases]
    })

@api_bp.route('/police/cases/<int:case_id>/status', methods=['PUT'])
@login_required
def api_police_update_case_status(case_id):
    if current_user.role not in ('police', 'admin'):
        return jsonify({'success': False, 'message': 'Unauthorized.'}), 403

    case = Case.query.get_or_404(case_id)
    data = request.get_json() or request.form
    new_status = data.get('status')
    summary = data.get('resolution_summary', '')

    if new_status:
        case.status = new_status
        if case.missing_person:
            case.missing_person.status = new_status
        if new_status in ('Resolved', 'Closed'):
            case.resolved_at = datetime.utcnow()
            case.resolution_summary = summary
        db.session.commit()

        if case.missing_person and case.missing_person.reporter_id:
            NotificationService.send_notification(
                user_id=case.missing_person.reporter_id,
                title=f"Case Status Update: #{case.case_number}",
                message=f"Investigation status set to '{new_status}'.",
                notif_type='status_change',
                link_url=f"/user/track-case?case_number={case.case_number}"
            )

        return jsonify({'success': True, 'message': 'Status updated.', 'case': case.to_dict()})

    return jsonify({'success': False, 'message': 'Status field required.'}), 400

@api_bp.route('/police/cases/<int:case_id>/notes', methods=['POST'])
@login_required
def api_police_add_note(case_id):
    if current_user.role not in ('police', 'admin'):
        return jsonify({'success': False, 'message': 'Unauthorized.'}), 403

    case = Case.query.get_or_404(case_id)
    data = request.get_json() or request.form
    title = data.get('title', 'Investigation Note').strip()
    content = data.get('content', '').strip()
    is_confidential = bool(data.get('is_confidential'))

    officer_profile = current_user.police_profile
    if not officer_profile:
        return jsonify({'success': False, 'message': 'No linked police profile found.'}), 400

    note = InvestigationNote(
        case_id=case.id,
        officer_id=officer_profile.id,
        note_title=title,
        note_content=content,
        is_confidential=is_confidential
    )
    db.session.add(note)
    db.session.commit()

    return jsonify({'success': True, 'message': 'Note added.', 'note': note.to_dict()}), 201

@api_bp.route('/police/matches/<int:match_id>/verify', methods=['PUT'])
@login_required
def api_police_verify_match(match_id):
    if current_user.role not in ('police', 'admin'):
        return jsonify({'success': False, 'message': 'Unauthorized.'}), 403

    match_result = AiMatchResult.query.get_or_404(match_id)
    data = request.get_json() or request.form
    action = data.get('action', 'verify')  # 'verify' or 'reject'
    notes = data.get('notes', '').strip()

    officer = current_user.police_profile

    if action == 'verify':
        match_result.verification_status = 'Verified Match'
        match_result.verified_by = officer.id if officer else None
        match_result.verification_notes = notes or "Confirmed face match by reviewing officer."
        match_result.verified_at = datetime.utcnow()

        # Update case and missing person status
        if match_result.case:
            match_result.case.status = 'Under Investigation'
            if match_result.missing_person:
                match_result.missing_person.status = 'Under Investigation'

        # Notify reporter
        if match_result.missing_person and match_result.missing_person.reporter_id:
            NotificationService.send_notification(
                user_id=match_result.missing_person.reporter_id,
                title="Verified Detection Update",
                message=f"Police officers have verified a CCTV detection for {match_result.missing_person.full_name}. Officers are responding.",
                notif_type='match_found',
                link_url=f"/user/track-case?case_number={match_result.missing_person.case_number}"
            )
        msg = "Match verified successfully."
    else:
        match_result.verification_status = 'Rejected Match'
        match_result.verified_by = officer.id if officer else None
        match_result.verification_notes = notes or "Rejected after human officer review."
        match_result.verified_at = datetime.utcnow()
        msg = "Match marked as rejected."

    db.session.commit()
    return jsonify({'success': True, 'message': msg, 'match': match_result.to_dict()})

# =====================================================================
# Notifications Endpoints
# =====================================================================

@api_bp.route('/notifications', methods=['GET'])
@login_required
def api_get_notifications():
    notifs = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(50).all()
    return jsonify({
        'success': True,
        'count': len(notifs),
        'notifications': [n.to_dict() for n in notifs]
    })

@api_bp.route('/notifications/<int:notif_id>/read', methods=['PUT'])
@login_required
def api_mark_notification_read(notif_id):
    notif = Notification.query.filter_by(id=notif_id, user_id=current_user.id).first_or_404()
    notif.is_read = True
    db.session.commit()
    return jsonify({'success': True, 'message': 'Notification marked as read.'})

# =====================================================================
# Analytics Endpoints
# =====================================================================

@api_bp.route('/analytics/overview', methods=['GET'])
def api_analytics_overview():
    return jsonify({'success': True, 'data': ReportService.get_overview_statistics()})

@api_bp.route('/analytics/area-wise', methods=['GET'])
def api_analytics_area():
    return jsonify({'success': True, 'data': ReportService.get_area_wise_statistics()})

@api_bp.route('/analytics/gender', methods=['GET'])
def api_analytics_gender():
    return jsonify({'success': True, 'data': ReportService.get_gender_statistics()})

@api_bp.route('/analytics/monthly', methods=['GET'])
def api_analytics_monthly():
    return jsonify({'success': True, 'data': ReportService.get_monthly_statistics()})

@api_bp.route('/analytics/cctv', methods=['GET'])
def api_analytics_cctv():
    return jsonify({'success': True, 'data': ReportService.get_cctv_statistics()})

@api_bp.route('/reports/export/csv', methods=['GET'])
@login_required
def api_export_csv():
    if current_user.role not in ('police', 'admin'):
        return jsonify({'success': False, 'message': 'Unauthorized.'}), 403
    csv_data = ReportService.export_cases_to_csv()
    return Response(
        csv_data,
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment;filename=missing_person_cases_{datetime.utcnow().strftime("%Y%m%d")}.csv'}
    )
