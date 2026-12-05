import unittest
import numpy as np
import cv2
from app.ai.face_detection import FaceDetector
from app.ai.face_recognition import FaceFeatureExtractor
from app.ai.face_matching import FaceMatcher

class TestAiFaceRecognition(unittest.TestCase):
    def setUp(self):
        self.detector = FaceDetector()
        self.extractor = FaceFeatureExtractor()
        self.matcher = FaceMatcher(threshold=0.60)

        # Generate a test image with synthetic face
        self.test_img = np.zeros((200, 200, 3), dtype=np.uint8)
        self.test_img[:] = (100, 150, 200)
        # Face ellipse
        cv2.ellipse(self.test_img, (100, 100), (50, 70), 0, 0, 360, (220, 200, 180), -1)
        # Eyes
        cv2.circle(self.test_img, (80, 85), 6, (40, 20, 10), -1)
        cv2.circle(self.test_img, (120, 85), 6, (40, 20, 10), -1)

    def test_feature_extraction_dimension(self):
        vec = self.extractor.extract_embedding(self.test_img)
        self.assertIsInstance(vec, list)
        self.assertEqual(len(vec), 512)

    def test_cosine_similarity_identical(self):
        vec1 = self.extractor.extract_embedding(self.test_img)
        vec2 = list(vec1)  # exact copy
        score = self.matcher.cosine_similarity(vec1, vec2)
        # Identical vectors should have similarity ~1.0
        self.assertAlmostEqual(score, 1.0, places=2)

    def test_database_matching_ranking(self):
        vec_query = self.extractor.extract_embedding(self.test_img)
        
        # Candidate records
        candidates = [
            {'missing_person_id': 1, 'full_name': 'Target Person', 'embedding_vector': vec_query},
            {'missing_person_id': 2, 'full_name': 'Different Person', 'embedding_vector': np.zeros(512).tolist()}
        ]

        matches = self.matcher.find_matches_in_database(vec_query, candidates)
        self.assertTrue(len(matches) > 0)
        self.assertEqual(matches[0]['missing_person_id'], 1)
        self.assertGreaterEqual(matches[0]['similarity_score'], 0.90)

if __name__ == '__main__':
    unittest.main()
