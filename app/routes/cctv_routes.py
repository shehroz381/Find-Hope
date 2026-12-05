import os
import time
import base64
import cv2
import numpy as np
from datetime import datetime
from flask import Blueprint, Response, jsonify, request, current_app, has_request_context
from flask_login import login_required, current_user
from app.models import db, CctvCamera, CctvDetection, AiMatchResult, FaceEmbedding, MissingPerson
from app.cctv.camera_stream import CameraStreamManager
from app.services.notification_service import NotificationService, LogService
from app.authentication.decorators import police_required
from app.ai.face_detection import FaceDetector
from app.ai.face_recognition import FaceFeatureExtractor
from app.ai.face_matching import FaceMatcher

cctv_bp = Blueprint('cctv', __name__)
stream_manager = CameraStreamManager()

_recent_webcam_alerts = {}  # {mp_id: timestamp}
_cached_detector = None
_cached_extractor = None


def _get_ai_pipeline():
    global _cached_detector, _cached_extractor
    if _cached_detector is None:
        _cached_detector = FaceDetector()
    if _cached_extractor is None:
        _cached_extractor = FaceFeatureExtractor()
    threshold = max(0.60, float(current_app.config.get('AI_SIMILARITY_THRESHOLD', 0.60)))
    return _cached_detector, _cached_extractor, FaceMatcher(threshold=threshold)


def _build_active_candidates(include_pending=True):
    """
    Loads all active FaceEmbedding records for missing persons (including newly
    reported 'Pending' cases as well as 'Approved'/'Active'/'Under Investigation').
    If any missing person with a primary photo lacks a current-model embedding,
    auto-enrolls their biometric vector immediately.
    """
    statuses = ('Pending', 'Approved', 'Active', 'Under Investigation') if include_pending else ('Approved', 'Active', 'Under Investigation')
    active_tag = FaceFeatureExtractor().active_model_tag

    persons = MissingPerson.query.filter(MissingPerson.status.in_(statuses)).all()
    if persons:
        valid_ids = {
            fe.missing_person_id
            for fe in FaceEmbedding.query.filter_by(source_type='missing_person').all()
            if fe.model_name == active_tag
        }
        needs_enroll = any((mp.id not in valid_ids) and bool(mp.primary_photo) for mp in persons)
        if needs_enroll:
            try:
                from app.ai.face_trainer import FaceBiometricTrainer
                base_dir = os.path.abspath(os.path.join(current_app.root_path, '..'))
                FaceBiometricTrainer(
                    similarity_threshold=max(0.60, float(current_app.config.get('AI_SIMILARITY_THRESHOLD', 0.60)))
                ).train_all_database_profiles(base_dir=base_dir, force_retrain=False)
            except Exception as enroll_err:
                current_app.logger.warning(f"Auto-enrollment check warning: {enroll_err}")

    candidate_embeddings = FaceEmbedding.query.filter_by(source_type='missing_person').all()
    return FaceMatcher.build_candidate_records(candidate_embeddings, allowed_statuses=statuses)


def make_candidates_loader(app_obj, include_pending=True):
    """
    Returns a thread-safe callable that refreshes active missing-person embeddings
    inside background camera worker threads.
    """
    def _loader():
        from app.models import db
        with app_obj.app_context():
            try:
                return _build_active_candidates(include_pending=include_pending)
            finally:
                db.session.remove()
    return _loader


def make_detection_callback(app_obj):
    """
    Returns a thread-safe callback persisting genuine >= 60% facial matches from
    continuous background CCTV / Laptop camera monitoring threads.
    """
    def _on_detect(cam, frame, crop, box, top_match):
        from app.models import db
        with app_obj.app_context():
            try:
                mp_id = top_match['missing_person_id']
                mp = db.session.get(MissingPerson, mp_id)
                if not mp:
                    return None

                match_score = float(top_match.get('similarity_score', 0.0))
                if match_score < 0.60:
                    return None

                conf_pct = round(match_score * 100.0, 1)
                cam_id_val = cam.id if isinstance(cam.id, int) else None
                if cam_id_val is None:
                    laptop_cam = CctvCamera.query.filter_by(camera_code='CAM-LAPTOP-01').first()
                    cam_id_val = laptop_cam.id if laptop_cam else None

                loc_name = getattr(cam, 'location_name', 'Laptop Built-in Camera') or 'Laptop Built-in Camera'
                ts_ms = int(time.time() * 1000)
                frames_dir = os.path.join(app_obj.config['UPLOAD_FOLDER'], 'cctv_frames')
                os.makedirs(frames_dir, exist_ok=True)
                f_name = f"live_full_{cam_id_val or 'dev'}_{ts_ms}.jpg"
                c_name = f"live_crop_{cam_id_val or 'dev'}_{ts_ms}.jpg"

                cv2.imwrite(os.path.join(frames_dir, f_name), frame)
                if crop is not None and crop.size > 0:
                    cv2.imwrite(os.path.join(frames_dir, c_name), crop)
                else:
                    cv2.imwrite(os.path.join(frames_dir, c_name), frame)

                frame_web_path = f"uploads/cctv_frames/{f_name}"
                crop_web_path = f"uploads/cctv_frames/{c_name}"
                det = CctvDetection(
                    camera_id=cam_id_val,
                    video_source_type='Live_RTSP',
                    frame_path=frame_web_path,
                    crop_face_path=crop_web_path,
                    location=loc_name,
                    detection_timestamp=datetime.utcnow(),
                    detected_faces_count=1,
                )
                db.session.add(det)
                db.session.flush()

                match_res = AiMatchResult(
                    detection_id=det.id,
                    missing_person_id=mp.id,
                    case_id=mp.case.id if mp.case else None,
                    similarity_score=match_score,
                    distance_metric='cosine',
                    distance_value=float(top_match.get('distance_value', 1.0 - match_score)),
                    verification_status='Possible Match',
                )
                db.session.add(match_res)
                db.session.commit()

                NotificationService.broadcast_match_detection(
                    missing_person=mp,
                    location_name=loc_name,
                    confidence=conf_pct,
                    match_id=match_res.id,
                    detection_id=det.id,
                )

                LogService.log_activity(
                    user_id=None,
                    action='PERSISTENT_CAMERA_MATCH',
                    entity_type='AiMatchResult',
                    entity_id=match_res.id,
                    details=f"Live camera ({getattr(cam, 'camera_code', 'CAM')}) match for {mp.full_name} ({conf_pct}% confidence)",
                    ip_address='127.0.0.1',
                )

                photo_url = mp.primary_photo
                if photo_url and not photo_url.startswith('/') and not photo_url.startswith('http'):
                    photo_url = '/' + photo_url

                return {
                    'id': match_res.id,
                    'detection_id': det.id,
                    'missing_person_id': mp.id,
                    'full_name': mp.full_name,
                    'case_number': mp.case_number or f"MP-{mp.id}",
                    'age': mp.age,
                    'gender': mp.gender,
                    'last_seen_location': mp.last_seen_location,
                    'photo_url': photo_url,
                    'crop_photo_url': f"/{crop_web_path}",
                    'frame_photo_url': f"/{frame_web_path}",
                    'similarity_score': conf_pct,
                    'confidence_percent': f"{conf_pct}%",
                    'location': loc_name,
                    'detection_time': det.detection_timestamp.strftime('%Y-%m-%d %H:%M:%S UTC'),
                }
            except Exception as e:
                app_obj.logger.error(f"Persistent detection save error: {e}")
                try:
                    db.session.rollback()
                except Exception:
                    pass
                return None
            finally:
                db.session.remove()

    return _on_detect


def handle_webcam_scan(image_b64, location="Laptop Built-in Camera", camera_id=None):
    if not image_b64:
        return {'success': False, 'message': 'No image data received'}, 400

    if ',' in image_b64:
        image_b64 = image_b64.split(',', 1)[1]

    try:
        img_bytes = base64.b64decode(image_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            return {'success': False, 'message': 'Failed to decode image frame'}, 400
    except Exception as e:
        return {'success': False, 'message': f'Image decode error: {str(e)}'}, 400

    detector, extractor, matcher = _get_ai_pipeline()

    faces = detector.detect_faces(frame)
    if not faces:
        return {
            'success': True,
            'faces_detected': 0,
            'matched': False,
            'boxes': []
        }, 200

    formatted_boxes = []
    for f in faces:
        box = f.get('box', (0, 0, 0, 0))
        formatted_boxes.append([int(box[0]), int(box[1]), int(box[2]), int(box[3])])

    candidates = _build_active_candidates(include_pending=True)

    top_overall_match = None
    matched_box = None
    matched_crop = None

    for f in faces:
        crop = f.get('crop')
        if crop is None or crop.size == 0:
            continue
        try:
            emb = extractor.extract_embedding(crop)
            sface_vec = None
            if f.get('aligned_112') is not None:
                sface_vec = extractor.extract_sface_embedding(f['aligned_112'])

            found_matches = matcher.find_matches_in_database(
                emb,
                candidates,
                top_k=1,
                query_landmark_ratios=f.get('landmark_ratios'),
                query_sface_vector=sface_vec,
                query_is_neural=bool(f.get('is_neural_face')),
                extractor=extractor,
                detector=detector,
            )
            if found_matches:
                m = found_matches[0]
                if top_overall_match is None or m['similarity_score'] > top_overall_match['similarity_score']:
                    top_overall_match = m
                    matched_box = f['box']
                    matched_crop = crop
        except Exception as err:
            current_app.logger.error(f"Error processing face crop embedding: {err}")

    # Strict 60% filter: if below threshold (or no facial match), never trigger alert or save match
    if not top_overall_match or float(top_overall_match.get('similarity_score', 0.0)) < matcher.threshold:
        return {
            'success': True,
            'faces_detected': len(faces),
            'matched': False,
            'threshold_percent': f"{int(round(matcher.threshold * 100))}%",
            'message': f"{len(faces)} face(s) scanned. No facial match >= {int(round(matcher.threshold * 100))}% threshold.",
            'boxes': formatted_boxes
        }, 200

    mp_id = top_overall_match['missing_person_id']
    mp = db.session.get(MissingPerson, mp_id)
    if not mp:
        return {
            'success': True,
            'faces_detected': len(faces),
            'matched': False,
            'boxes': formatted_boxes
        }, 200

    match_score = float(top_overall_match['similarity_score'])
    conf_pct = round(match_score * 100, 1)

    current_time = time.time()
    last_alert_time = _recent_webcam_alerts.get(mp_id, 0)
    is_new_alert = (current_time - last_alert_time) > 25 or current_app.config.get('TESTING', False)

    match_id = None
    det_id = None
    crop_url = None
    frame_url = None
    timestamp_str = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')

    # Resolve valid camera FK safely so webcam scan never hits FK errors
    resolved_camera_id = None
    if camera_id is not None:
        try:
            cam_obj = db.session.get(CctvCamera, int(camera_id))
            if cam_obj:
                resolved_camera_id = cam_obj.id
        except Exception:
            resolved_camera_id = None
    if resolved_camera_id is None:
        laptop_cam = CctvCamera.query.filter_by(camera_code='CAM-LAPTOP-01').first()
        if laptop_cam:
            resolved_camera_id = laptop_cam.id

    if is_new_alert:
        _recent_webcam_alerts[mp_id] = current_time

        ts_ms = int(current_time * 1000)
        cctv_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'cctv_frames')
        os.makedirs(cctv_dir, exist_ok=True)
        frame_filename = f"webcam_full_{ts_ms}.jpg"
        crop_filename = f"webcam_crop_{ts_ms}.jpg"
        cv2.imwrite(os.path.join(cctv_dir, frame_filename), frame)
        if matched_crop is not None:
            cv2.imwrite(os.path.join(cctv_dir, crop_filename), matched_crop)
        else:
            cv2.imwrite(os.path.join(cctv_dir, crop_filename), frame)

        frame_web_path = f"uploads/cctv_frames/{frame_filename}"
        crop_web_path = f"uploads/cctv_frames/{crop_filename}"
        crop_url = f"/{crop_web_path}"
        frame_url = f"/{frame_web_path}"

        det = CctvDetection(
            camera_id=resolved_camera_id,
            video_source_type='Live_RTSP',
            frame_path=frame_web_path,
            crop_face_path=crop_web_path,
            location=location,
            detection_timestamp=datetime.utcnow(),
            detected_faces_count=len(faces)
        )
        db.session.add(det)
        db.session.flush()
        det_id = det.id

        match_entry = AiMatchResult(
            detection_id=det.id,
            missing_person_id=mp.id,
            case_id=mp.case.id if mp.case else None,
            similarity_score=match_score,
            distance_metric='cosine',
            distance_value=float(top_overall_match.get('distance_value', 1.0 - match_score)),
            verification_status='Possible Match'
        )
        db.session.add(match_entry)
        db.session.commit()
        match_id = match_entry.id

        NotificationService.broadcast_match_detection(
            missing_person=mp,
            location_name=location,
            confidence=conf_pct,
            match_id=match_id,
            detection_id=det_id
        )

        user_id = current_user.id if (has_request_context() and current_user and current_user.is_authenticated) else None
        client_ip = request.remote_addr if has_request_context() else '127.0.0.1'
        LogService.log_activity(
            user_id=user_id,
            action='WEBCAM_CCTV_MATCH',
            entity_type='AiMatchResult',
            entity_id=match_id,
            details=f"Live Laptop Camera facial match for {mp.full_name} ({conf_pct}% confidence)",
            ip_address=client_ip
        )

    photo_url = mp.primary_photo
    if photo_url and not photo_url.startswith('/') and not photo_url.startswith('http'):
        photo_url = '/' + photo_url

    return {
        'success': True,
        'faces_detected': len(faces),
        'matched': True,
        'is_new_alert': is_new_alert,
        'match': {
            'id': match_id,
            'detection_id': det_id,
            'missing_person_id': mp.id,
            'full_name': mp.full_name,
            'case_number': mp.case_number or f"MP-{mp.id}",
            'age': mp.age,
            'gender': mp.gender,
            'last_seen_location': mp.last_seen_location,
            'photo_url': photo_url,
            'crop_photo_url': crop_url,
            'frame_photo_url': frame_url,
            'similarity_score': conf_pct,
            'confidence_percent': f"{conf_pct}%",
            'facial_confidence_percent': top_overall_match.get('facial_similarity_percent', f"{conf_pct}%"),
            'supporting_traits': top_overall_match.get('supporting_traits', ''),
            'detection_time': timestamp_str,
            'location': location,
            'box': [int(matched_box[0]), int(matched_box[1]), int(matched_box[2]), int(matched_box[3])] if matched_box else None
        },
        'boxes': formatted_boxes
    }, 200


@cctv_bp.route('/scan-webcam-frame', methods=['POST'])
def scan_webcam():
    data = request.get_json() or {}
    image_b64 = data.get('image')
    location = data.get('location', 'Laptop Built-in Camera')
    camera_id = data.get('camera_id')
    res_data, status_code = handle_webcam_scan(image_b64, location, camera_id)
    return jsonify(res_data), status_code


@cctv_bp.route('/release-local-cameras', methods=['POST'])
@login_required
@police_required
def release_local_cameras():
    """
    Releases any backend OpenCV monitor holding a local webcam/USB camera device
    so the browser can acquire exclusive access cleanly without 'already in use' errors.
    """
    released = stream_manager.release_local_cameras()
    # Sync DB status for released local cameras
    for cid in released:
        if isinstance(cid, int):
            cam = db.session.get(CctvCamera, cid)
            if cam and cam.status == 'Monitoring':
                cam.status = 'Online'
    if released:
        db.session.commit()
    return jsonify({'success': True, 'released': released})


@cctv_bp.route('/connect', methods=['POST'])
@login_required
@police_required
def connect_by_camera_id():
    """
    Connects to any surveillance camera by its database Camera ID (e.g. '2'),
    Camera Code (e.g. 'CAM-TS-01'), or physical USB/device index ('0', '1', '2').
    """
    data = request.get_json() or {}
    raw_ident = str(data.get('camera_identifier', '')).strip()
    if not raw_ident:
        return jsonify({'success': False, 'message': 'Please enter a Camera ID or Camera Code.'}), 400

    # 1. Lookup by numeric DB ID or Camera Code
    cam = None
    if raw_ident.isdigit():
        cam = db.session.get(CctvCamera, int(raw_ident))
    if cam is None:
        cam = CctvCamera.query.filter(CctvCamera.camera_code.ilike(raw_ident)).first()

    if cam is not None:
        is_local = stream_manager.is_local_source(cam.rtsp_url)
        return jsonify({
            'success': True,
            'camera_id': cam.id,
            'camera_code': cam.camera_code,
            'camera_name': cam.camera_name,
            'location_name': cam.location_name,
            'stream_url': f"/cctv/stream/{cam.id}",
            'is_local': is_local
        })

    # 2. Check if numeric hardware device index (external USB / auxiliary camera)
    if raw_ident.isdigit():
        idx = int(raw_ident)
        connected, msg, resolution, fps = stream_manager.test_connection(str(idx))
        if not connected:
            return jsonify({
                'success': False,
                'message': f"No registered Camera ID '{idx}' and no physical camera found at Device Index {idx}. ({msg})"
            }), 404
        return jsonify({
            'success': True,
            'camera_id': f"device:{idx}",
            'camera_code': f"CAM-DEV-{idx}",
            'camera_name': f"External Camera Device #{idx} ({resolution or 'Live'})",
            'location_name': f"Hardware Camera ID {idx}",
            'stream_url': f"/cctv/stream/device/{idx}",
            'is_local': True
        })

    return jsonify({
        'success': False,
        'message': f"Camera '{raw_ident}' not found. Enter a valid Camera ID (e.g. 2, 3), Code (e.g. CAM-TS-01), or USB Device Index."
    }), 404


def generate_mjpeg_frames(camera):
    """
    Generator yielding multipart MJPEG frames for real-time web video feed.
    Automatically unregisters the viewer on disconnect so hardware is released.
    """
    cam_id = camera.id
    stream_manager.register_viewer(cam_id)
    try:
        while True:
            frame_bytes = stream_manager.get_latest_frame(cam_id)
            if frame_bytes is None:
                sim_frame = stream_manager._generate_simulated_frame(camera)
                _, jpeg = cv2.imencode('.jpg', sim_frame)
                frame_bytes = jpeg.tobytes()

            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            time.sleep(0.04)
    finally:
        stream_manager.unregister_viewer(cam_id)


def _get_or_create_laptop_camera():
    cam = CctvCamera.query.filter_by(camera_code='CAM-LAPTOP-01').first()
    if cam is None:
        cam = CctvCamera(
            camera_code='CAM-LAPTOP-01',
            camera_name='Laptop Built-in Camera',
            location_name='Police Laptop Workstation',
            rtsp_url='0',
            status='Online',
            is_active=True,
        )
        db.session.add(cam)
        db.session.commit()
    return cam


@cctv_bp.route('/cameras/local-devices', methods=['GET'])
@login_required
@police_required
def list_local_devices():
    devices = stream_manager.enumerate_local_devices(max_index=3)
    return jsonify({'success': True, 'devices': devices})


@cctv_bp.route('/laptop-camera/start', methods=['POST'])
@login_required
@police_required
def start_laptop_camera():
    """
    Starts persistent background AI monitoring using the physical laptop webcam
    (or selected local camera device index). Continues running across page
    navigation until /laptop-camera/stop is explicitly called.
    """
    data = request.get_json(silent=True) or {}
    raw_idx = str(data.get('device_index', '0')).strip()
    device_index = int(raw_idx) if raw_idx.isdigit() else 0
    location = str(data.get('location', '')).strip()

    cam = _get_or_create_laptop_camera()
    cam.rtsp_url = str(device_index)
    if location:
        cam.location_name = location
    cam.is_active = True
    db.session.commit()

    app_obj = current_app._get_current_object()
    candidates = _build_active_candidates(include_pending=True)
    loader = make_candidates_loader(app_obj, include_pending=True)
    on_detect = make_detection_callback(app_obj)
    simulate_fallback = bool(current_app.config.get('TESTING', False))

    ok, msg = stream_manager.start_monitoring(
        cam,
        candidate_records=candidates,
        on_detection_callback=on_detect,
        manual=True,
        candidates_loader=loader,
        simulate_if_unavailable=simulate_fallback,
    )
    if not ok:
        return jsonify({'success': False, 'message': msg}), 409

    opened, err_msg, resolution = stream_manager.wait_for_stream_open(cam.id, timeout=4.5)
    if not opened:
        cam.status = 'Offline'
        db.session.commit()
        return jsonify({
            'success': False,
            'message': err_msg or f'Could not open Camera Device {device_index}.',
        }), 409

    cam.status = 'Monitoring'
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Persistent AI laptop camera surveillance active.',
        'camera_id': cam.id,
        'camera_code': cam.camera_code,
        'camera_name': cam.camera_name,
        'location_name': cam.location_name,
        'device_index': device_index,
        'resolution': resolution or '640x480',
        'stream_url': '/cctv/laptop-camera/stream',
        'active_candidates_count': len(candidates),
    })


@cctv_bp.route('/laptop-camera/stop', methods=['POST'])
@login_required
@police_required
def stop_laptop_camera():
    """
    Explicitly deactivates the persistent laptop camera stream and releases hardware.
    """
    cam = CctvCamera.query.filter_by(camera_code='CAM-LAPTOP-01').first()
    if cam:
        stream_manager.stop_monitoring(cam.id)
        cam.status = 'Online'

    released = stream_manager.release_local_cameras()
    for cid in released:
        if isinstance(cid, int):
            c_obj = db.session.get(CctvCamera, cid)
            if c_obj and c_obj.status == 'Monitoring':
                c_obj.status = 'Online'
    db.session.commit()
    return jsonify({'success': True, 'message': 'Laptop camera deactivated and released.'})


@cctv_bp.route('/laptop-camera/status', methods=['GET'])
@login_required
def laptop_camera_status():
    """
    Returns whether persistent laptop camera monitoring is currently running,
    allowing UI pages and navbar indicators to persist seamlessly across navigation.
    """
    if current_user.role not in ('police', 'admin'):
        return jsonify({'active': False})

    status = stream_manager.get_active_local_status()
    if not status:
        return jsonify({'active': False})

    status['stream_url'] = '/cctv/laptop-camera/stream'
    return jsonify(status)


@cctv_bp.route('/laptop-camera/stream')
@login_required
@police_required
def laptop_camera_stream():
    """
    Live MJPEG stream of the persistent laptop camera monitor with AI face tracking boxes.
    Disconnecting the HTTP <img> socket on page navigation does NOT stop monitoring.
    """
    active = stream_manager.get_active_local_status()
    if not active:
        return jsonify({'success': False, 'message': 'Laptop camera is not active.'}), 409

    cam = db.session.get(CctvCamera, active['camera_id']) if isinstance(active.get('camera_id'), int) else _get_or_create_laptop_camera()
    if not stream_manager.is_monitoring(cam.id):
        return jsonify({'success': False, 'message': 'Laptop camera is not active.'}), 409

    return Response(
        generate_mjpeg_frames(cam),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )


@cctv_bp.route('/stream/<int:camera_id>')
def stream_feed(camera_id):
    camera = CctvCamera.query.get_or_404(camera_id)
    if not stream_manager.is_monitoring(camera_id):
        app_obj = current_app._get_current_object()
        candidates = _build_active_candidates(include_pending=True)
        stream_manager.start_monitoring(
            camera,
            candidates,
            on_detection_callback=make_detection_callback(app_obj),
            manual=False,
            candidates_loader=make_candidates_loader(app_obj, include_pending=True),
        )

    return Response(
        generate_mjpeg_frames(camera),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )


@cctv_bp.route('/stream/device/<int:device_index>')
@login_required
@police_required
def stream_device_feed(device_index):
    from types import SimpleNamespace
    cam_key = f"device:{device_index}"
    pseudo_cam = SimpleNamespace(
        id=cam_key,
        camera_code=f"CAM-DEV-{device_index}",
        camera_name=f"Connected Camera Device #{device_index}",
        location_name=f"Hardware Camera ID {device_index}",
        rtsp_url=str(device_index),
        status="Online"
    )
    if not stream_manager.is_monitoring(cam_key):
        app_obj = current_app._get_current_object()
        candidates = _build_active_candidates(include_pending=True)
        stream_manager.start_device_stream(
            device_index,
            candidates,
            on_detection_callback=make_detection_callback(app_obj),
            candidates_loader=make_candidates_loader(app_obj, include_pending=True),
        )

    return Response(
        generate_mjpeg_frames(pseudo_cam),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )


@cctv_bp.route('/test-connection', methods=['POST'])
@login_required
@police_required
def test_rtsp():
    data = request.get_json() or {}
    rtsp_url = data.get('rtsp_url')
    connected, msg, resolution, fps = stream_manager.test_connection(rtsp_url)
    return jsonify({
        'success': connected,
        'message': msg,
        'resolution': resolution,
        'fps': fps
    })
