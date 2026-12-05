import os
import cv2
import time
import threading
import logging
from types import SimpleNamespace
from datetime import datetime
from app.ai.face_detection import FaceDetector
from app.ai.face_recognition import FaceFeatureExtractor
from app.ai.face_matching import FaceMatcher

logger = logging.getLogger(__name__)


class CameraStreamManager:
    """
    Manages active live RTSP streams, local camera devices (by Camera ID),
    and simulated camera nodes. Provides thread-safe MJPEG frame generation
    with automatic hardware release when viewers disconnect, plus background
    AI facial recognition (threshold >= 0.60).
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(CameraStreamManager, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self.active_monitors = {}  # {camera_id: {...}}
        self.detector = FaceDetector()
        self.extractor = FaceFeatureExtractor()
        self.matcher = FaceMatcher(threshold=0.60)
        self._initialized = True

    @staticmethod
    def is_local_source(rtsp_url):
        if rtsp_url is None:
            return False
        s = str(rtsp_url).strip().lower()
        return s == 'webcam' or s.isdigit()

    def test_connection(self, rtsp_url):
        """
        Tests if an RTSP/HTTP URL or local device ID ('0', '1', 'webcam') can be opened.
        Returns: (is_connected, message, resolution, fps)
        """
        if rtsp_url is None or str(rtsp_url).strip() == '':
            return False, "No stream URL provided", None, None

        raw = str(rtsp_url).strip()
        source = 0 if raw.lower() == 'webcam' else (int(raw) if raw.isdigit() else raw)

        try:
            if isinstance(source, int) and os.name == 'nt':
                cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
            else:
                cap = cv2.VideoCapture(source)

            if not cap.isOpened():
                return False, f"Failed to connect to stream source: {rtsp_url}", None, None

            ret, frame = cap.read()
            if not ret or frame is None:
                cap.release()
                return False, "Connected but failed to retrieve video frame.", None, None

            h, w = frame.shape[:2]
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            cap.release()
            return True, "Stream connected successfully.", f"{w}x{h}", int(fps)
        except Exception as e:
            return False, f"Error connecting to stream: {str(e)}", None, None

    @staticmethod
    def _parse_local_device_index(rtsp_url):
        if rtsp_url is None:
            return None
        s = str(rtsp_url).strip().lower()
        if s == 'webcam':
            return 0
        if s.isdigit():
            return int(s)
        return None

    def _release_conflicting_local_source(self, source_raw, exclude_camera_id=None):
        """
        Ensures no other active monitor is already holding the same physical local camera device index.
        """
        target_idx = self._parse_local_device_index(source_raw)
        if target_idx is None:
            return

        with self._lock:
            conflicting = [
                cid for cid, mon in self.active_monitors.items()
                if cid != exclude_camera_id and mon.get('device_index') == target_idx
            ]

        for cid in conflicting:
            self.stop_monitoring(cid)

    def start_monitoring(
        self,
        camera,
        candidate_records=None,
        on_detection_callback=None,
        manual=True,
        candidates_loader=None,
        simulate_if_unavailable=True,
    ):
        """
        Starts background monitoring/streaming thread for a camera.
        When manual=False (passive viewer), disconnecting all viewers automatically
        releases the camera hardware. When manual=True, monitoring persists across
        page navigation until stop_monitoring() is explicitly called.
        """
        camera_id = camera.id
        source_raw = str(getattr(camera, 'rtsp_url', '') or '').strip()
        is_local = self.is_local_source(source_raw)
        device_index = self._parse_local_device_index(source_raw) if is_local else None
        loc_name = getattr(camera, 'location_name', 'Unknown Location')

        restart_required = False
        with self._lock:
            if camera_id in self.active_monitors:
                existing = self.active_monitors[camera_id]
                if existing.get('source_raw') == source_raw and existing.get('status') != 'Error':
                    if manual:
                        existing['manual_monitoring'] = True
                        existing['status'] = 'Monitoring'
                    if candidates_loader is not None:
                        existing['candidates_loader'] = candidates_loader
                    if on_detection_callback is not None:
                        existing['on_detection_callback'] = on_detection_callback
                    if loc_name:
                        existing['location_name'] = loc_name
                    return True, "Camera is already being monitored."
                restart_required = True

        if restart_required:
            self.stop_monitoring(camera_id)

        if is_local:
            self._release_conflicting_local_source(source_raw, exclude_camera_id=camera_id)

        stop_event = threading.Event()
        ready_event = threading.Event()

        cam_snapshot = SimpleNamespace(
            id=camera_id,
            camera_code=getattr(camera, 'camera_code', f'CAM-{camera_id}'),
            camera_name=getattr(camera, 'camera_name', f'Camera {camera_id}'),
            location_name=loc_name,
            rtsp_url=source_raw,
            status=getattr(camera, 'status', 'Online'),
        )

        with self._lock:
            stream_thread = threading.Thread(
                target=self._monitor_loop,
                args=(cam_snapshot, list(candidate_records or []), stop_event, ready_event),
                daemon=True
            )
            self.active_monitors[camera_id] = {
                'thread': stream_thread,
                'stop_event': stop_event,
                'ready_event': ready_event,
                'latest_frame': None,
                'camera_id': camera_id,
                'camera_name': cam_snapshot.camera_name,
                'camera_code': cam_snapshot.camera_code,
                'location_name': loc_name,
                'source_raw': source_raw,
                'device_index': device_index,
                'is_local_device': is_local,
                'manual_monitoring': bool(manual),
                'simulate_if_unavailable': bool(simulate_if_unavailable),
                'candidates_loader': candidates_loader,
                'on_detection_callback': on_detection_callback,
                'viewers': 0,
                'status': 'Monitoring' if manual else 'Streaming',
                'camera_opened': False,
                'camera_error': None,
                'resolution': None,
                'faces_detected': 0,
                'scans_run': 0,
                'matches_detected': 0,
                'active_candidates_count': len(candidate_records or []),
                'last_match': None,
                'started_at': datetime.utcnow().isoformat() + 'Z',
            }

        stream_thread.start()
        return True, "Monitoring started successfully."

    def start_device_stream(self, device_index, candidate_records=None, on_detection_callback=None, candidates_loader=None):
        """
        Starts an ad-hoc live MJPEG stream for a local camera device index (0, 1, 2...).
        """
        cam_key = f"device:{device_index}"
        pseudo_cam = SimpleNamespace(
            id=cam_key,
            camera_code=f"CAM-DEV-{device_index}",
            camera_name=f"Connected Camera Device #{device_index}",
            location_name=f"Camera Device Index {device_index}",
            rtsp_url=str(device_index),
            status="Online"
        )
        return self.start_monitoring(
            pseudo_cam,
            candidate_records,
            on_detection_callback=on_detection_callback,
            manual=False,
            candidates_loader=candidates_loader,
        )

    def wait_for_stream_open(self, camera_id, timeout=4.0):
        with self._lock:
            mon = self.active_monitors.get(camera_id)
            if not mon:
                return False, "Camera monitor not found.", None
            ready_evt = mon.get('ready_event')

        if ready_evt is not None:
            ready_evt.wait(timeout=timeout)

        with self._lock:
            mon = self.active_monitors.get(camera_id)
            if not mon:
                return False, "Could not open camera hardware.", None
            return (
                bool(mon.get('camera_opened')),
                mon.get('camera_error'),
                mon.get('resolution'),
            )

    def _serialize_monitor(self, mon):
        return {
            'active': True,
            'camera_id': mon.get('camera_id'),
            'camera_code': mon.get('camera_code'),
            'camera_name': mon.get('camera_name'),
            'location_name': mon.get('location_name'),
            'device_index': mon.get('device_index'),
            'is_local_device': bool(mon.get('is_local_device')),
            'manual_monitoring': bool(mon.get('manual_monitoring')),
            'status': mon.get('status'),
            'camera_opened': bool(mon.get('camera_opened')),
            'camera_error': mon.get('camera_error'),
            'resolution': mon.get('resolution'),
            'faces_detected': int(mon.get('faces_detected', 0)),
            'scans_run': int(mon.get('scans_run', 0)),
            'matches_detected': int(mon.get('matches_detected', 0)),
            'active_candidates_count': int(mon.get('active_candidates_count', 0)),
            'last_match': mon.get('last_match'),
            'started_at': mon.get('started_at'),
        }

    def get_monitor_status(self, camera_id):
        with self._lock:
            mon = self.active_monitors.get(camera_id)
            if not mon:
                return None
            return self._serialize_monitor(mon)

    def get_active_local_status(self):
        """
        Returns live status for the persistent built-in / local laptop monitor if active.
        """
        with self._lock:
            preferred = None
            fallback = None
            for mon in self.active_monitors.values():
                if not mon.get('manual_monitoring') or not mon.get('is_local_device'):
                    continue
                if mon.get('camera_code') == 'CAM-LAPTOP-01':
                    preferred = self._serialize_monitor(mon)
                    break
                if fallback is None:
                    fallback = self._serialize_monitor(mon)
            return preferred or fallback

    def enumerate_local_devices(self, max_index=3):
        """
        Lists available local webcam/USB camera indices without disturbing currently
        active streams already holding a device.
        """
        with self._lock:
            active_indices = {
                mon.get('device_index'): mon.get('camera_name')
                for mon in self.active_monitors.values()
                if mon.get('device_index') is not None
            }

        devices = []
        for idx in range(max_index + 1):
            if idx in active_indices:
                label = "Laptop Built-in Camera (Active)" if idx == 0 else f"USB / External Camera #{idx} (Active)"
                devices.append({'index': idx, 'name': label, 'active': True, 'available': True})
                continue

            available = False
            res_txt = None
            cap = None
            try:
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if os.name == 'nt' else cv2.VideoCapture(idx)
                if cap is not None and cap.isOpened():
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        available = True
                        h, w = frame.shape[:2]
                        res_txt = f"{w}x{h}"
            except Exception:
                available = False
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass

            if idx == 0 or available:
                base = "Laptop Built-in Camera" if idx == 0 else f"Camera Device #{idx}"
                suffix = f" ({res_txt})" if res_txt else ""
                devices.append({
                    'index': idx,
                    'name': f"{base}{suffix}",
                    'active': False,
                    'available': available or idx == 0,
                })
        return devices

    def register_viewer(self, camera_id):
        with self._lock:
            if camera_id in self.active_monitors:
                self.active_monitors[camera_id]['viewers'] += 1

    def unregister_viewer(self, camera_id):
        should_stop = False
        with self._lock:
            mon = self.active_monitors.get(camera_id)
            if mon:
                mon['viewers'] = max(0, mon['viewers'] - 1)
                if mon['viewers'] == 0 and not mon.get('manual_monitoring', False):
                    should_stop = True

        if should_stop:
            self.stop_monitoring(camera_id)

    def stop_monitoring(self, camera_id):
        """
        Stops background monitoring for the camera and waits for hardware release.
        """
        monitor = None
        with self._lock:
            if camera_id in self.active_monitors:
                monitor = self.active_monitors.pop(camera_id)
                monitor['stop_event'].set()
                monitor['status'] = 'Stopped'

        if monitor:
            thread = monitor.get('thread')
            if thread and thread.is_alive() and thread is not threading.current_thread():
                thread.join(timeout=3.0)
            return True, "Monitoring stopped."
        return False, "Camera was not being monitored."

    def release_local_cameras(self):
        """
        Stops and releases any active OpenCV monitor holding a local webcam/USB device
        so the browser's built-in laptop camera access never gets 'Camera already in use'.
        """
        with self._lock:
            local_ids = [
                cid for cid, mon in self.active_monitors.items()
                if mon.get('is_local_device')
            ]

        released = []
        for cid in local_ids:
            ok, _ = self.stop_monitoring(cid)
            if ok:
                released.append(cid)
        return released

    def is_monitoring(self, camera_id):
        with self._lock:
            return camera_id in self.active_monitors

    def get_latest_frame(self, camera_id):
        with self._lock:
            if camera_id in self.active_monitors:
                return self.active_monitors[camera_id].get('latest_frame')
        return None

    @staticmethod
    def _draw_tracking_overlay(frame, tracked_boxes, faces_count, active_refs):
        """
        Draws visual HUD tracking boxes and status overlay onto a copy of the frame.
        Cyan brackets = live face tracking (below 60% match threshold, no alert).
        Crimson red brackets = genuine biometric match (>= 60%).
        """
        out = frame.copy()
        h_img, w_img = out.shape[:2]

        for item in tracked_boxes:
            x, y, w, h = item['box']
            is_match = item['is_match']
            label = item['label']
            color = (68, 68, 239) if is_match else (250, 210, 56)  # BGR
            thickness = 2

            # Outer subtle box + crisp targeting corner brackets
            cv2.rectangle(out, (x, y), (x + w, y + h), color, 1)
            c_len = max(12, min(28, int(min(w, h) * 0.25)))
            # Top-left
            cv2.line(out, (x, y), (x + c_len, y), color, thickness)
            cv2.line(out, (x, y), (x, y + c_len), color, thickness)
            # Top-right
            cv2.line(out, (x + w, y), (x + w - c_len, y), color, thickness)
            cv2.line(out, (x + w, y), (x + w, y + c_len), color, thickness)
            # Bottom-left
            cv2.line(out, (x, y + h), (x + c_len, y + h), color, thickness)
            cv2.line(out, (x, y + h), (x, y + h - c_len), color, thickness)
            # Bottom-right
            cv2.line(out, (x + w, y + h), (x + w - c_len, y + h), color, thickness)
            cv2.line(out, (x + w, y + h), (x + w, y + h - c_len), color, thickness)

            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
            ly = y - 8 if y > 26 else y + h + th + 12
            bg_top = max(0, ly - th - 6)
            bg_bot = min(h_img, ly + 4)
            cv2.rectangle(out, (x, bg_top), (min(w_img, x + tw + 12), bg_bot), color, -1)
            text_color = (255, 255, 255) if is_match else (15, 23, 42)
            cv2.putText(out, label, (x + 6, ly), cv2.FONT_HERSHEY_SIMPLEX, 0.48, text_color, 1, cv2.LINE_AA)

        return out

    def _monitor_loop(self, camera, candidate_records, stop_event, ready_event):
        """
        Background monitoring worker loop with safe hardware release and live AI tracking.
        """
        source = camera.rtsp_url
        is_local = self.is_local_source(source)
        if is_local:
            source = self._parse_local_device_index(source)

        with self._lock:
            mon_init = self.active_monitors.get(camera.id, {})
            simulate_if_unavailable = bool(mon_init.get('simulate_if_unavailable', True))

        cap = None
        if isinstance(source, int) and os.name == 'nt':
            cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
            if cap is None or not cap.isOpened():
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
                cap = cv2.VideoCapture(source)
        elif source is not None and str(source).strip() != '':
            cap = cv2.VideoCapture(source)

        if cap is not None and cap.isOpened() and is_local:
            try:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                pass

        active_candidates = list(candidate_records or [])
        last_candidate_refresh = 0.0
        recent_matches = {}
        tracked_boxes = []
        last_faces_count = 0
        frame_count = 0
        failed_reads = 0

        logger.info(f"Started monitoring stream for {camera.camera_code}")

        try:
            if (cap is None or not cap.isOpened()) and not simulate_if_unavailable:
                err_msg = (
                    f"Could not open camera hardware (Device ID {source}). "
                    "Make sure the webcam is not being used by another app."
                )
                with self._lock:
                    mon = self.active_monitors.get(camera.id)
                    if mon:
                        mon['camera_opened'] = False
                        mon['status'] = 'Error'
                        mon['camera_error'] = err_msg
                logger.warning(f"{camera.camera_code}: {err_msg}")
                return

            while not stop_event.is_set():
                if cap is None or not cap.isOpened():
                    frame = self._generate_simulated_frame(camera)
                    with self._lock:
                        mon = self.active_monitors.get(camera.id)
                        if mon and not mon.get('camera_opened'):
                            mon['camera_opened'] = True
                            mon['resolution'] = '640x480'
                    ready_event.set()
                    stop_event.wait(0.08)
                else:
                    ret, frame = cap.read()
                    if not ret or frame is None:
                        failed_reads += 1
                        if failed_reads > 25 and not simulate_if_unavailable:
                            err_msg = "Camera opened but stopped sending video frames."
                            with self._lock:
                                mon = self.active_monitors.get(camera.id)
                                if mon:
                                    mon['camera_opened'] = False
                                    mon['status'] = 'Error'
                                    mon['camera_error'] = err_msg
                            break
                        stop_event.wait(0.08)
                        continue
                    failed_reads = 0
                    h_f, w_f = frame.shape[:2]
                    with self._lock:
                        mon = self.active_monitors.get(camera.id)
                        if mon and not mon.get('camera_opened'):
                            mon['camera_opened'] = True
                            mon['resolution'] = f"{w_f}x{h_f}"
                    ready_event.set()

                frame_count += 1

                # Refresh active missing-person candidates periodically so new reports are tracked immediately
                now_ts = time.time()
                with self._lock:
                    mon = self.active_monitors.get(camera.id)
                    loader = mon.get('candidates_loader') if mon else None
                    on_detection_callback = mon.get('on_detection_callback') if mon else None

                if loader is not None and (now_ts - last_candidate_refresh) >= 4.0:
                    try:
                        refreshed = loader()
                        if refreshed is not None:
                            active_candidates = list(refreshed)
                            with self._lock:
                                if camera.id in self.active_monitors:
                                    self.active_monitors[camera.id]['active_candidates_count'] = len(active_candidates)
                        last_candidate_refresh = now_ts
                    except Exception as load_err:
                        logger.error(f"Error refreshing candidate embeddings: {load_err}")

                # Every 6th frame, run continuous face detection & strict >= 60% facial recognition
                if frame_count % 6 == 0:
                    try:
                        faces = self.detector.detect_faces(frame)
                        last_faces_count = len(faces)
                        new_tracked = []
                        new_last_match = None

                        for face_item in faces:
                            crop = face_item['crop']
                            box = face_item['box']
                            matched_entry = None

                            if active_candidates and crop is not None and crop.size > 0:
                                embedding = self.extractor.extract_embedding(crop)
                                sface_vec = None
                                if face_item.get('aligned_112') is not None:
                                    sface_vec = self.extractor.extract_sface_embedding(face_item['aligned_112'])
                                matches = self.matcher.find_matches_in_database(
                                    embedding,
                                    active_candidates,
                                    query_landmark_ratios=face_item.get('landmark_ratios'),
                                    query_sface_vector=sface_vec,
                                    query_is_neural=bool(face_item.get('is_neural_face')),
                                    extractor=self.extractor,
                                    detector=self.detector,
                                )

                                if matches:
                                    top_match = matches[0]
                                    mp_id = top_match['missing_person_id']
                                    conf_pct = round(float(top_match['similarity_score']) * 100.0, 1)
                                    matched_entry = top_match

                                    new_tracked.append({
                                        'box': box,
                                        'is_match': True,
                                        'label': f"MATCH: {top_match['full_name']} ({conf_pct}%)",
                                    })

                                    # Duplicate suppression (25 seconds) before persisting DB alerts
                                    if mp_id not in recent_matches or (now_ts - recent_matches[mp_id]) > 25:
                                        recent_matches[mp_id] = now_ts
                                        saved_info = None
                                        if on_detection_callback:
                                            saved_info = on_detection_callback(camera, frame, crop, box, top_match)
                                        new_last_match = saved_info or {
                                            'missing_person_id': mp_id,
                                            'full_name': top_match['full_name'],
                                            'case_number': top_match.get('case_number', f'MP-{mp_id}'),
                                            'similarity_score': conf_pct,
                                            'confidence_percent': f"{conf_pct}%",
                                            'location': getattr(camera, 'location_name', 'Laptop Built-in Camera'),
                                            'detection_time': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC'),
                                        }
                            if matched_entry is None:
                                lbl = "TRACKING FACE (NO MATCH)" if active_candidates else "FACE DETECTED"
                                new_tracked.append({
                                    'box': box,
                                    'is_match': False,
                                    'label': lbl,
                                })

                        tracked_boxes = new_tracked
                        with self._lock:
                            mon = self.active_monitors.get(camera.id)
                            if mon:
                                mon['faces_detected'] = last_faces_count
                                mon['scans_run'] = int(mon.get('scans_run', 0)) + 1
                                mon['active_candidates_count'] = len(active_candidates)
                                if new_last_match is not None:
                                    mon['matches_detected'] = int(mon.get('matches_detected', 0)) + 1
                                    mon['last_match'] = new_last_match
                    except Exception as err:
                        logger.error(f"Error during AI monitoring frame processing: {err}")

                display_frame = self._draw_tracking_overlay(
                    frame,
                    tracked_boxes,
                    last_faces_count,
                    len(active_candidates),
                )
                ret_enc, jpeg = cv2.imencode('.jpg', display_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                if ret_enc:
                    with self._lock:
                        if camera.id in self.active_monitors:
                            self.active_monitors[camera.id]['latest_frame'] = jpeg.tobytes()

                stop_event.wait(0.04)  # ~25 FPS
        finally:
            ready_event.set()
            if cap is not None:
                try:
                    if cap.isOpened():
                        cap.release()
                except Exception:
                    pass
            with self._lock:
                mon = self.active_monitors.get(camera.id)
                if mon and mon.get('status') == 'Error':
                    self.active_monitors.pop(camera.id, None)
            logger.info(f"Stopped monitoring stream for {camera.camera_code}")

    def _generate_simulated_frame(self, camera):
        """
        Generates simulated CCTV surveillance frame with live timestamp and camera telemetry.
        """
        import numpy as np
        h, w = 480, 640
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        cv2.line(frame, (0, int(h / 2)), (w, int(h / 2)), (30, 30, 30), 1)
        cv2.line(frame, (int(w / 2), 0), (int(w / 2), h), (30, 30, 30), 1)

        ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-4]
        cv2.putText(frame, f"LIVE REC [*]  {camera.camera_code} - {camera.camera_name}", (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        cv2.putText(frame, f"LOC: {camera.location_name}", (20, 65),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.52, (200, 200, 200), 1)
        cv2.putText(frame, f"TIME: {ts}", (20, 95),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
        cv2.putText(frame, "STATUS: AI FACIAL SURVEILLANCE ACTIVE (THRESHOLD >= 60%)", (20, h - 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 220, 255), 1)
        return frame
