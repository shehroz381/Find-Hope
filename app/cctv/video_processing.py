import os
import cv2
import time
import logging
from datetime import datetime
from app.ai.face_detection import FaceDetector
from app.ai.face_recognition import FaceFeatureExtractor
from app.ai.face_matching import FaceMatcher

logger = logging.getLogger(__name__)


class VideoProcessor:
    """
    Processes recorded CCTV footage files.
    Extracts frames at configured sample rate, detects human faces via YuNet,
    extracts Facenet512 facial embeddings (no clothing color), and compares them
    against registered missing persons with strict >= 60% confidence threshold.
    """
    def __init__(self, sample_interval=10, similarity_threshold=0.60):
        self.sample_interval = sample_interval
        self.detector = FaceDetector()
        self.extractor = FaceFeatureExtractor()
        self.matcher = FaceMatcher(threshold=max(0.60, float(similarity_threshold)))

    def process_video_file(self, video_path, location_name, candidate_records, output_dir, camera_id=None):
        """
        Processes a recorded video file.
        Returns a dict with:
        {
            'total_frames': int,
            'processed_frames': int,
            'duration_sec': float,
            'detections': list of detection dicts with match results
        }
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video file not found at {video_path}")

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise ValueError(f"Could not open video file: {video_path}")

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        duration_sec = total_frames / fps if fps > 0 else 0

        frame_idx = 0
        processed_count = 0
        detections = []
        recent_matches = {}

        frames_dir = os.path.join(output_dir, 'cctv_frames')
        os.makedirs(frames_dir, exist_ok=True)

        try:
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break

                if frame_idx % self.sample_interval == 0:
                    processed_count += 1
                    faces = self.detector.detect_faces(frame)

                    for i, face_item in enumerate(faces):
                        crop = face_item['crop']
                        embedding = self.extractor.extract_embedding(crop)
                        sface_vec = None
                        if face_item.get('aligned_112') is not None:
                            sface_vec = self.extractor.extract_sface_embedding(face_item['aligned_112'])

                        matches = self.matcher.find_matches_in_database(
                            embedding,
                            candidate_records,
                            query_landmark_ratios=face_item.get('landmark_ratios'),
                            query_sface_vector=sface_vec,
                            query_is_neural=bool(face_item.get('is_neural_face')),
                            extractor=self.extractor,
                            detector=self.detector,
                        )

                        if matches:
                            timestamp_now = datetime.utcnow()
                            top_match = matches[0]
                            mp_id = top_match['missing_person_id']

                            last_time = recent_matches.get(mp_id)
                            if last_time and (time.time() - last_time) < 15:
                                continue

                            recent_matches[mp_id] = time.time()

                            frame_filename = f"cctv_f{frame_idx}_{int(time.time()*1000)}.jpg"
                            crop_filename = f"cctv_crop_{frame_idx}_{i}_{int(time.time()*1000)}.jpg"
                            frame_save_path = os.path.join(frames_dir, frame_filename)
                            crop_save_path = os.path.join(frames_dir, crop_filename)

                            disp_frame = frame.copy()
                            bx, by, bw, bh = face_item['box']
                            cv2.rectangle(disp_frame, (bx, by), (bx + bw, by + bh), (0, 0, 255), 2)
                            label = f"{top_match.get('full_name', 'Match')} ({top_match.get('similarity_percent', '')})"
                            cv2.putText(disp_frame, label, (bx, max(20, by - 10)),
                                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

                            cv2.imwrite(frame_save_path, disp_frame)
                            cv2.imwrite(crop_save_path, crop)

                            rel_frame_path = f"uploads/cctv_frames/{frame_filename}"
                            rel_crop_path = f"uploads/cctv_frames/{crop_filename}"

                            detections.append({
                                'camera_id': camera_id,
                                'frame_idx': frame_idx,
                                'location': location_name,
                                'frame_path': rel_frame_path,
                                'crop_face_path': rel_crop_path,
                                'detection_timestamp': timestamp_now,
                                'detected_faces_count': len(faces),
                                'matches': matches
                            })

                frame_idx += 1
        finally:
            cap.release()

        return {
            'total_frames': total_frames,
            'processed_frames': processed_count,
            'duration_sec': round(duration_sec, 2),
            'detections': detections
        }
