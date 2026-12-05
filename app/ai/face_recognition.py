import os
import threading
import logging
from pathlib import Path
import numpy as np
import cv2

logger = logging.getLogger(__name__)


class FaceFeatureExtractor:
    """
    Extracts 512-dimensional L2-normalized facial identity embeddings.

    Uses DeepFace (Facenet512 ONNX neural model) as the primary biometric
    extractor—focusing strictly on facial features and never clothing color.
    Includes a pure grayscale facial-structure fallback (multi-scale HOG +
    Sobel edge gradients, zero color histograms) when weights are offline.
    """
    _init_lock = threading.Lock()
    _shared_deepface = None
    _shared_weights_ready = False
    _shared_checked = False
    _shared_sface = None
    _shared_sface_ready = False
    _shared_sface_checked = False
    _sface_lock = threading.Lock()
    _sface_profile_cache = {}
    _project_root = Path(__file__).resolve().parent.parent.parent

    def __init__(self, model_name='Facenet512'):
        self.model_name = model_name
        self._deepface = None
        self._deepface_available = False
        self._sface = None
        self._sface_available = False
        self._check_deepface()
        self._check_sface()

    @classmethod
    def _weights_exist_for_model(cls, model_name):
        if model_name == 'Facenet512':
            weight_file = 'facenet512_weights.onnx'
        elif model_name == 'Facenet':
            weight_file = 'facenet_weights.onnx'
        else:
            weight_file = None

        if not weight_file:
            return True

        candidates = [
            Path(os.environ.get('DEEPFACE_HOME', str(Path.home()))) / '.deepface' / 'weights' / weight_file,
            Path.home() / '.deepface' / 'weights' / weight_file,
        ]
        for cand in candidates:
            try:
                if cand.exists() and cand.is_file() and cand.stat().st_size > 10_000_000:
                    return True
            except PermissionError:
                continue
            except Exception:
                continue
        return False

    def _check_deepface(self):
        with self._init_lock:
            if not FaceFeatureExtractor._shared_checked:
                FaceFeatureExtractor._shared_checked = True
                try:
                    if self._weights_exist_for_model(self.model_name):
                        from deepface import DeepFace
                        # Warm up and cache the model session once
                        DeepFace.build_model(self.model_name)
                        FaceFeatureExtractor._shared_deepface = DeepFace
                        FaceFeatureExtractor._shared_weights_ready = True
                        logger.info(f"DeepFace ({self.model_name}) neural model loaded and cached.")
                    else:
                        logger.info("DeepFace weights not locally cached; using grayscale facial structure extractor.")
                except Exception as e:
                    FaceFeatureExtractor._shared_deepface = None
                    FaceFeatureExtractor._shared_weights_ready = False
                    logger.info(f"DeepFace not available, using facial structure extractor: {e}")

            self._deepface = FaceFeatureExtractor._shared_deepface
            self._deepface_available = FaceFeatureExtractor._shared_weights_ready

    @classmethod
    def _resolve_sface_weights(cls):
        candidates = [
            Path(os.environ.get('DEEPFACE_HOME', str(Path.home()))) / '.deepface' / 'weights' / 'face_recognition_sface_2021dec.onnx',
            Path.home() / '.deepface' / 'weights' / 'face_recognition_sface_2021dec.onnx',
            Path(__file__).resolve().parent / 'weights' / 'face_recognition_sface_2021dec.onnx',
        ]
        for cand in candidates:
            try:
                if cand.exists() and cand.is_file() and cand.stat().st_size > 10_000_000:
                    return str(cand)
            except PermissionError:
                continue
            except Exception:
                continue
        return None

    def _check_sface(self):
        with self._init_lock:
            if not FaceFeatureExtractor._shared_sface_checked:
                FaceFeatureExtractor._shared_sface_checked = True
                try:
                    sface_path = self._resolve_sface_weights()
                    if sface_path and hasattr(cv2, 'FaceRecognizerSF'):
                        FaceFeatureExtractor._shared_sface = cv2.FaceRecognizerSF.create(sface_path, '')
                        FaceFeatureExtractor._shared_sface_ready = True
                        logger.info("OpenCV SFace neural model loaded and cached.")
                except Exception as e:
                    FaceFeatureExtractor._shared_sface = None
                    FaceFeatureExtractor._shared_sface_ready = False
                    logger.info(f"SFace model unavailable, continuing with primary encoder: {e}")

            self._sface = FaceFeatureExtractor._shared_sface
            self._sface_available = FaceFeatureExtractor._shared_sface_ready

    @property
    def active_model_tag(self):
        if self._deepface_available and self._sface_available:
            return f"{self.model_name}+SFace-Trained"
        if self._deepface_available:
            return f"{self.model_name}-Trained"
        return "OpenCV-GrayFace-512"

    def extract_sface_embedding(self, aligned_or_bgr, use_tta=False):
        """
        Extracts 128-D L2-normalized OpenCV SFace facial embedding from a
        5-point YuNet aligned 112x112 face crop (zero clothing/background).
        """
        if not self._sface_available or self._sface is None or aligned_or_bgr is None:
            return None

        if isinstance(aligned_or_bgr, str):
            img_bgr = cv2.imread(aligned_or_bgr)
        else:
            img_bgr = aligned_or_bgr

        if img_bgr is None or img_bgr.size == 0:
            return None

        if img_bgr.shape[0] != 112 or img_bgr.shape[1] != 112:
            img_bgr = cv2.resize(img_bgr, (112, 112), interpolation=cv2.INTER_AREA)

        views = [img_bgr]
        if use_tta:
            views.append(cv2.flip(img_bgr, 1))

        vecs = []
        with self._sface_lock:
            for view in views:
                feat = self._sface.feature(view)
                if feat is not None and feat.size > 0:
                    vec = feat.flatten().astype(np.float32)
                    n = np.linalg.norm(vec)
                    if n > 0:
                        vecs.append(vec / n)

        if not vecs:
            return None
        proto = np.mean(np.stack(vecs, axis=0), axis=0).astype(np.float32)
        n = np.linalg.norm(proto)
        return (proto / n).tolist() if n > 0 else None

    def get_candidate_sface_profile(self, photo_path, detector=None):
        """
        Detects (via YuNet enrollment mode), aligns, and caches the SFace vector
        and real-face domain flag for a stored MissingPerson photo path.
        """
        if not photo_path:
            return None

        raw_str = str(photo_path).lstrip('/')
        cand_path = Path(raw_str)
        if not cand_path.is_absolute():
            cand_path = self._project_root / raw_str

        if not cand_path.exists():
            return None

        abs_key = str(cand_path.resolve())
        try:
            mtime = cand_path.stat().st_mtime
        except Exception:
            mtime = 0.0

        with self._sface_lock:
            cached = FaceFeatureExtractor._sface_profile_cache.get(abs_key)
            if cached and cached.get('mtime') == mtime:
                return cached

        if detector is None:
            from app.ai.face_detection import FaceDetector
            detector = FaceDetector()

        try:
            details = detector.detect_primary_face_details(abs_key, enrollment_mode=True)
        except Exception:
            details = None

        is_neural = bool(details and details.get('is_neural_face'))
        sface_vec = None
        landmark_ratios = details.get('landmark_ratios') if details else None

        if is_neural and details.get('aligned_112') is not None and self._sface_available:
            sface_vec = self.extract_sface_embedding(details['aligned_112'], use_tta=True)

        profile = {
            'mtime': mtime,
            'is_neural_face': is_neural,
            'sface_vector': sface_vec,
            'landmark_ratios': landmark_ratios,
        }
        with self._sface_lock:
            FaceFeatureExtractor._sface_profile_cache[abs_key] = profile
        return profile

    def _run_deepface_single(self, img_bgr):
        res = self._deepface.represent(
            img_path=img_bgr,
            model_name=self.model_name,
            detector_backend='skip',
            enforce_detection=False,
            align=False
        )
        if res and len(res) > 0 and 'embedding' in res[0]:
            vec = np.array(res[0]['embedding'], dtype=np.float32)
            norm = np.linalg.norm(vec)
            if norm > 0:
                return vec / norm
        return None

    @staticmethod
    def _clahe_normalize_bgr(img_bgr):
        """Normalizes facial luminance via CLAHE on L-channel without altering identity."""
        lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l_eq = clahe.apply(l_ch)
        return cv2.cvtColor(cv2.merge((l_eq, a_ch, b_ch)), cv2.COLOR_LAB2BGR)

    def extract_embedding(self, face_image_input, use_tta=False):
        """
        Extracts 512-dimensional L2-normalized facial embedding.
        Input: file path or numpy BGR face crop array.
        When use_tta=True, computes a trained multi-view prototype across the
        aligned face, horizontal mirror, and illumination-normalized view.
        """
        if isinstance(face_image_input, str):
            if not os.path.exists(face_image_input):
                raise FileNotFoundError(f"Image not found at {face_image_input}")
            img_bgr = cv2.imread(face_image_input)
        else:
            img_bgr = face_image_input

        if img_bgr is None or img_bgr.size == 0:
            raise ValueError("Invalid face image passed to feature extractor.")

        if self._deepface_available and self._deepface is not None:
            try:
                # Always blend raw + CLAHE-normalized view for indoor webcam shadow/white-balance robustness
                views = [img_bgr, self._clahe_normalize_bgr(img_bgr)]
                if use_tta:
                    views.append(cv2.flip(img_bgr, 1))

                vecs = []
                for view in views:
                    v = self._run_deepface_single(view)
                    if v is not None:
                        vecs.append(v)

                if vecs:
                    proto = np.mean(np.stack(vecs, axis=0), axis=0).astype(np.float32)
                    norm = np.linalg.norm(proto)
                    if norm > 0:
                        proto = proto / norm
                    return proto.tolist()
            except Exception as e:
                logger.warning(f"DeepFace extraction exception: {e}. Falling back to grayscale facial structure extractor.")

        return self._extract_opencv_embedding(img_bgr)

    def _extract_opencv_embedding(self, img_bgr):
        """
        Pure grayscale facial-structure descriptor (512-D).
        Zero color histograms are used so clothing or background color never
        influences matching. Zero-centered and L2-normalized.
        """
        resized = cv2.resize(img_bgr, (128, 128), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(gray)

        # 1. Full-face HOG gradient descriptor (256 dims)
        hog = cv2.HOGDescriptor((128, 128), (32, 32), (16, 16), (16, 16), 8)
        hog_feats = hog.compute(gray).flatten()
        if len(hog_feats) >= 256:
            indices = np.linspace(0, len(hog_feats) - 1, 256, dtype=int)
            hog_256 = hog_feats[indices]
        else:
            hog_256 = np.pad(hog_feats, (0, 256 - len(hog_feats)), 'constant')

        # 2. Inner facial features (eyes/nose/mouth center 80x80) HOG (128 dims)
        center_face = cv2.resize(gray[20:112, 24:104], (64, 64), interpolation=cv2.INTER_AREA)
        hog_center = cv2.HOGDescriptor((64, 64), (16, 16), (8, 8), (8, 8), 8)
        center_feats = hog_center.compute(center_face).flatten()
        if len(center_feats) >= 128:
            c_idx = np.linspace(0, len(center_feats) - 1, 128, dtype=int)
            center_128 = center_feats[c_idx]
        else:
            center_128 = np.pad(center_feats, (0, 128 - len(center_feats)), 'constant')

        # 3. Structural Sobel edge-magnitude & Laplacian geometry (128 dims)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        grad_mag = cv2.magnitude(gx, gy)
        grad_8x8 = cv2.resize(grad_mag, (8, 8), interpolation=cv2.INTER_AREA).flatten()
        n_grad = np.linalg.norm(grad_8x8)
        if n_grad > 0:
            grad_8x8 = grad_8x8 / n_grad

        lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
        lap_8x8 = cv2.resize(lap, (8, 8), interpolation=cv2.INTER_AREA).flatten()
        n_lap = np.linalg.norm(lap_8x8)
        if n_lap > 0:
            lap_8x8 = lap_8x8 / n_lap

        struct_128 = np.concatenate([grad_8x8, lap_8x8])

        # Combine to 512-D and zero-center so unrelated faces center near 0.0 cosine similarity
        full_512 = np.concatenate([hog_256, center_128, struct_128]).astype(np.float32)
        full_512 = full_512 - np.mean(full_512)
        norm_total = np.linalg.norm(full_512)
        if norm_total > 0:
            full_512 = full_512 / norm_total

        return full_512.tolist()
