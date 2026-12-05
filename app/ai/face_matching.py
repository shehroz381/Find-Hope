import math
import numpy as np


_DEEPFACE_COSINE_CONF_PARAMS = {
    'Facenet512': {
        'threshold_dist': 0.30,
        'w': -5.868251768046832,
        'b': 0.8674084834913275,
        'normalizer': 1.384316,
        'denorm_max_true': 62.19495119465813,
        'denorm_min_true': 40.700922463435305,
        'denorm_max_false': 39.96947059787277,
        'denorm_min_false': 0.6687247052303562,
    },
    'SFace': {
        'threshold_dist': 0.593,
        'w': -6.531673506288863,
        'b': 2.2217245506456895,
        'normalizer': 1.147363,
        'denorm_max_true': 81.04135659361265,
        'denorm_min_true': 26.26225160110723,
        'denorm_max_false': 23.62218403514688,
        'denorm_min_false': 1.3256149092319998,
    },
}


class FaceMatcher:
    """
    Calculates calibrated biometric facial similarity scores and distances.

    Primary factor: Calibrated Facenet512 + SFace neural facial identity verification
    (strictly enforcing >= 60% calibrated facial confidence). Supporting features
    include 5-point facial landmark geometry ratios and non-clothing descriptors.
    Clothing color is never used as matching evidence.
    """
    def __init__(self, threshold=0.60, metric='cosine'):
        self.threshold = float(threshold)
        self.metric = metric

    @staticmethod
    def calibrate_cosine_confidence(cos_sim, model_name='Facenet512'):
        """
        Converts raw cosine similarity for a specific neural face model into
        calibrated match probability in [0.0, 1.0] using DeepFace's verified
        logistic calibration curves so unrelated faces stay well below 0.50
        and 0.60 represents genuine biometric match certainty.
        """
        c = max(0.0, min(1.0, float(cos_sim)))
        if c <= 0.0:
            return 0.0
        if c >= 0.9999:
            return 1.0

        cfg = _DEEPFACE_COSINE_CONF_PARAMS.get(model_name)
        if not cfg:
            return c

        dist = 1.0 - c
        verified = dist <= cfg['threshold_dist']
        norm_dist = dist / cfg['normalizer'] if cfg['normalizer'] > 1 else dist
        z = cfg['w'] * norm_dist + cfg['b']
        prob_pct = 100.0 / (1.0 + math.exp(-max(-60.0, min(60.0, z))))

        if verified:
            min_orig = cfg['denorm_min_true']
            max_orig = cfg['denorm_max_true']
            min_tgt = max(51.0, min_orig)
            max_tgt = 100.0
        else:
            min_orig = cfg['denorm_min_false']
            max_orig = cfg['denorm_max_false']
            min_tgt = 0.0
            max_tgt = min(49.0, int(max_orig))

        span = max(1e-6, max_orig - min_orig)
        calibrated = ((prob_pct - min_orig) / span) * (max_tgt - min_tgt) + min_tgt
        if verified:
            calibrated = max(51.0, min(100.0, calibrated))
        else:
            calibrated = max(0.0, min(49.0, calibrated))

        return round(calibrated / 100.0, 4)

    @staticmethod
    def build_candidate_records(embeddings, allowed_statuses=None):
        """
        Normalizes active MissingPerson + FaceEmbedding records for consistent
        facial biometric lookup across live webcam, CCTV, video, and photo search.
        """
        records = []
        for fe in embeddings:
            mp = fe.missing_person
            if not mp:
                continue
            if allowed_statuses and mp.status not in allowed_statuses:
                continue
            records.append({
                'missing_person_id': mp.id,
                'case_id': mp.case.id if mp.case else None,
                'case_number': mp.case_number,
                'full_name': mp.full_name,
                'age': mp.age,
                'gender': mp.gender,
                'identification_marks': mp.identification_marks,
                'last_seen_location': mp.last_seen_location,
                'photo': mp.primary_photo,
                'model_name': fe.model_name,
                'embedding_vector': fe.get_vector(),
            })
        return records

    @staticmethod
    def cosine_similarity(vec_a, vec_b):
        """
        Computes true non-negative cosine similarity in [0.0, 1.0].
        Does NOT inflate unrelated orthogonal/negative vectors to 0.50+.
        """
        a = np.asarray(vec_a, dtype=np.float32)
        b = np.asarray(vec_b, dtype=np.float32)
        if a.size == 0 or b.size == 0 or a.shape != b.shape:
            return 0.0
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        dot = np.dot(a, b)
        raw_cos = float(np.clip(dot / (norm_a * norm_b), -1.0, 1.0))
        return max(0.0, raw_cos)

    @staticmethod
    def cosine_distance(vec_a, vec_b):
        """
        Computes cosine distance: 1.0 - cosine_similarity.
        """
        return 1.0 - FaceMatcher.cosine_similarity(vec_a, vec_b)

    @staticmethod
    def euclidean_distance(vec_a, vec_b):
        """
        Computes Euclidean (L2) distance between normalized embeddings.
        """
        a = np.asarray(vec_a, dtype=np.float32)
        b = np.asarray(vec_b, dtype=np.float32)
        if a.size == 0 or b.size == 0 or a.shape != b.shape:
            return float('inf')
        return float(np.linalg.norm(a - b))

    @staticmethod
    def compute_landmark_similarity(ratios_a, ratios_b):
        """
        Computes supporting facial-landmark geometric similarity in [0.0, 1.0]
        from 5-point facial proportions (eye spacing, nose/mouth ratios).
        """
        if not ratios_a or not ratios_b:
            return None
        ra = np.asarray(ratios_a, dtype=np.float32)
        rb = np.asarray(ratios_b, dtype=np.float32)
        if ra.shape != rb.shape or ra.size == 0:
            return None
        rel_diff = float(np.mean(np.abs(ra - rb) / (np.maximum(np.abs(ra), np.abs(rb)) + 1e-5)))
        return max(0.0, min(1.0, 1.0 - rel_diff))

    def compare_vectors(self, vec_a, vec_b):
        """
        Compares two embedding vectors.
        Returns: (is_match, similarity_score, distance_value)
        """
        sim_score = self.cosine_similarity(vec_a, vec_b)
        dist_val = 1.0 - sim_score if self.metric == 'cosine' else self.euclidean_distance(vec_a, vec_b)
        is_match = sim_score >= self.threshold
        return is_match, sim_score, dist_val

    def find_matches_in_database(
        self,
        query_vector,
        candidate_records,
        top_k=5,
        query_landmark_ratios=None,
        query_sface_vector=None,
        query_is_neural=None,
        extractor=None,
        detector=None,
    ):
        """
        Compares query_vector against candidate records.
        Enforces a strict primary facial similarity gate (>= self.threshold, default 0.60)
        using calibrated Facenet512 confidence and SFace dual-model consensus whenever
        neural face detectors are active. Supporting features (landmark geometry and
        registered physical descriptors) are attached only after facial identity passes.
        """
        results = []
        for record in candidate_records:
            target_vec = record.get('embedding_vector')
            if not target_vec:
                continue

            model_tag = str(record.get('model_name') or '')
            is_neural_record = model_tag.startswith('Facenet512')

            if is_neural_record:
                raw_cos = self.cosine_similarity(query_vector, target_vec)
                facenet_conf = self.calibrate_cosine_confidence(raw_cos, 'Facenet512')
                cand_landmark_ratios = record.get('landmark_ratios')

                cand_profile = None
                if extractor is not None:
                    cand_profile = extractor.get_candidate_sface_profile(
                        record.get('photo'),
                        detector=detector
                    )

                if cand_profile is not None:
                    # Prevent a live real human camera face from ever matching a synthetic placeholder
                    if query_is_neural is True and not cand_profile.get('is_neural_face'):
                        continue

                    if cand_landmark_ratios is None:
                        cand_landmark_ratios = cand_profile.get('landmark_ratios')

                    cand_sface_vec = cand_profile.get('sface_vector')
                    if query_sface_vector is not None and cand_sface_vec:
                        sface_cos = self.cosine_similarity(query_sface_vector, cand_sface_vec)
                        sface_conf = self.calibrate_cosine_confidence(sface_cos, 'SFace')

                        # Anti-disagreement guards: neither encoder may strongly contradict the match
                        if sface_conf < 0.52 or facenet_conf < 0.22:
                            continue

                        consensus = (0.62 * sface_conf) + (0.38 * facenet_conf)
                        if consensus < self.threshold or max(sface_conf, facenet_conf) < self.threshold:
                            continue

                        facial_score = consensus
                        dist = 1.0 - facial_score
                    elif query_is_neural is True and getattr(extractor, '_sface_available', False):
                        continue
                    else:
                        if facenet_conf < self.threshold:
                            continue
                        facial_score = facenet_conf
                        dist = 1.0 - facial_score
                else:
                    if facenet_conf < self.threshold:
                        continue
                    facial_score = facenet_conf
                    dist = 1.0 - facial_score
            else:
                is_match, facial_score, dist = self.compare_vectors(query_vector, target_vec)
                if not is_match or facial_score < self.threshold:
                    continue
                cand_landmark_ratios = record.get('landmark_ratios')

            # L2 geometric consistency on normalized 512-D vectors
            l2_dist = self.euclidean_distance(query_vector, target_vec)

            # Optional supporting facial landmark geometry corroboration
            landmark_score = self.compute_landmark_similarity(
                query_landmark_ratios,
                cand_landmark_ratios
            )

            if landmark_score is not None:
                combined_score = min(1.0, (0.94 * facial_score) + (0.06 * landmark_score))
                final_score = max(self.threshold, combined_score)
            else:
                final_score = facial_score

            # Assemble supporting non-clothing physical context for officer verification
            traits = []
            if record.get('age'):
                traits.append(f"Age {record['age']}")
            if record.get('gender'):
                traits.append(str(record['gender']))
            if record.get('identification_marks'):
                traits.append(str(record['identification_marks']))

            match_item = dict(record)
            match_item['similarity_score'] = round(final_score, 4)
            match_item['similarity_percent'] = f"{round(final_score * 100, 1)}%"
            match_item['facial_similarity_score'] = round(facial_score, 4)
            match_item['facial_similarity_percent'] = f"{round(facial_score * 100, 1)}%"
            match_item['landmark_similarity_percent'] = f"{round(landmark_score * 100, 1)}%" if landmark_score is not None else None
            match_item['supporting_traits'] = " • ".join(traits) if traits else "Facial biometric identity verified"
            match_item['distance_value'] = round(dist, 4)
            match_item['l2_distance'] = round(l2_dist, 4)
            match_item['distance_metric'] = self.metric
            match_item['verification_status'] = 'Possible Match'
            results.append(match_item)

        results.sort(key=lambda x: x['similarity_score'], reverse=True)
        return results[:top_k]
