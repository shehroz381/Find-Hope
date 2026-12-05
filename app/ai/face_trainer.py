import os
import json
import logging
from datetime import datetime
from pathlib import Path
from app.ai.face_detection import FaceDetector
from app.ai.face_recognition import FaceFeatureExtractor

logger = logging.getLogger(__name__)


class FaceBiometricTrainer:
    """
    Biometric Enrollment & Model Training Manager for Missing Person Identification.

    Trains L2-normalized multi-view facial prototype embeddings (original aligned
    face + horizontal mirror + CLAHE illumination-normalized view) using YuNet
    alignment and Facenet512, upgrades legacy embeddings in the database, and
    persists training calibration metadata.
    """
    META_PATH = Path(__file__).resolve().parent / 'trained_model_meta.json'

    def __init__(self, model_name='Facenet512', similarity_threshold=0.60):
        self.detector = FaceDetector()
        self.extractor = FaceFeatureExtractor(model_name=model_name)
        self.similarity_threshold = float(similarity_threshold)

    def train_person_prototype(self, image_path, save_crop_path=None):
        """
        Detects the primary face, aligns it cleanly without clothing/background,
        and generates a trained 512-D multi-view facial prototype vector.
        Returns: (embedding_vec, face_details_dict)
        """
        details = self.detector.detect_primary_face_details(
            image_path,
            save_path=save_crop_path,
            enrollment_mode=True
        )
        if details is not None and details.get('crop') is not None:
            target = details['crop']
            confidence = details.get('confidence', 0.95)
            box = details.get('box')
            landmark_ratios = details.get('landmark_ratios')
        else:
            target = image_path
            confidence = 0.85
            box = None
            landmark_ratios = None

        embedding_vec = self.extractor.extract_embedding(target, use_tta=True)
        # Pre-warm SFace profile cache so first CCTV/webcam frame has 0 extra latency
        if getattr(self.extractor, '_sface_available', False):
            self.extractor.get_candidate_sface_profile(image_path, detector=self.detector)

        bbox_str = f"{box[0]},{box[1]},{box[2]},{box[3]}" if box else None

        return embedding_vec, {
            'confidence': confidence,
            'bbox_str': bbox_str,
            'landmark_ratios': landmark_ratios,
            'model_name': self.extractor.active_model_tag,
        }

    def train_and_sync_database_embeddings(self, base_dir=None, force_retrain=False):
        """
        Trains / upgrades all MissingPerson facial embeddings in the active
        SQLAlchemy database session so every stored vector matches the active
        trained Facenet512 model and excludes legacy color-histogram vectors.
        """
        from app.models import db, MissingPerson, FaceEmbedding

        if base_dir is None:
            base_dir = Path(__file__).resolve().parent.parent.parent
        else:
            base_dir = Path(base_dir)

        active_tag = self.extractor.active_model_tag
        trained_count = 0
        skipped_count = 0

        persons = MissingPerson.query.all()
        for mp in persons:
            photo_rel = (mp.primary_photo or '').lstrip('/')
            if not photo_rel:
                skipped_count += 1
                continue

            photo_disk = base_dir / photo_rel
            if not photo_disk.exists():
                skipped_count += 1
                continue

            existing = FaceEmbedding.query.filter_by(
                missing_person_id=mp.id,
                source_type='missing_person'
            ).first()

            if existing and not force_retrain and existing.model_name == active_tag:
                skipped_count += 1
                continue

            try:
                emb_vec, meta = self.train_person_prototype(str(photo_disk))
                if existing:
                    existing.set_vector(emb_vec)
                    existing.model_name = meta['model_name']
                    existing.face_confidence = float(meta['confidence'])
                    if meta['bbox_str']:
                        existing.bounding_box = meta['bbox_str']
                else:
                    new_fe = FaceEmbedding(
                        missing_person_id=mp.id,
                        source_type='missing_person',
                        model_name=meta['model_name'],
                        face_confidence=float(meta['confidence']),
                        bounding_box=meta['bbox_str']
                    )
                    new_fe.set_vector(emb_vec)
                    db.session.add(new_fe)
                trained_count += 1
            except Exception as exc:
                logger.warning(f"Could not train embedding for MP #{mp.id} ({mp.full_name}): {exc}")
                skipped_count += 1

        if trained_count > 0:
            db.session.commit()

        summary = {
            'trained_at_utc': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S'),
            'active_model': active_tag,
            'detector': 'YuNet-ONNX' if self.detector.yunet is not None else 'Haar-Fallback',
            'sface_verified': bool(getattr(self.extractor, '_sface_available', False)),
            'similarity_threshold': self.similarity_threshold,
            'clothing_color_used': False,
            'trained_or_upgraded_count': trained_count,
            'already_synced_or_skipped': skipped_count,
            'total_missing_persons': len(persons),
        }

        try:
            self.META_PATH.write_text(json.dumps(summary, indent=2), encoding='utf-8')
        except Exception as exc:
            logger.warning(f"Could not persist training metadata: {exc}")

        return summary
