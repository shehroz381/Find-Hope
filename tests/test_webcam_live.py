import os
import unittest
import base64
import numpy as np
import cv2
from app import create_app
from app.models import db, User, MissingPerson, FaceEmbedding, Notification
from app.utils.db_seed import seed_database
from app.routes.cctv_routes import handle_webcam_scan

class TestWebcamLiveMatching(unittest.TestCase):
    def setUp(self):
        from datetime import date
        from app.routes.cctv_routes import _recent_webcam_alerts
        from app.utils.db_seed import create_sample_avatar
        from app.services.case_service import CaseService

        _recent_webcam_alerts.clear()
        self.app = create_app('testing')
        self.app_context = self.app.app_context()
        self.app_context.push()
        seed_database(self.app)

        if FaceEmbedding.query.filter_by(source_type='missing_person').first() is None:
            citizen = User.query.filter_by(role='user').first()
            avatar_rel = 'uploads/missing_persons/test_fixture_avatar.jpg'
            avatar_disk = os.path.join(self.app.config['MP_UPLOAD_FOLDER'], 'test_fixture_avatar.jpg')
            create_sample_avatar(avatar_disk, 'Test Fixture', variant=1)
            mp, _ = CaseService.register_missing_person(
                reporter_id=citizen.id,
                data={
                    'full_name': 'Test Fixture Person',
                    'age': '25',
                    'gender': 'Male',
                    'last_seen_location': 'Test Station',
                    'last_seen_date': date(2026, 12, 1),
                    'relationship': 'Sibling',
                },
                photo_web_path=avatar_rel,
                photo_disk_path=avatar_disk,
            )
            mp.status = 'Active'
            if mp.case:
                mp.case.status = 'Active'
            db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def test_live_webcam_match_and_multirole_notifications(self):
        fe = FaceEmbedding.query.filter_by(source_type='missing_person').first()
        self.assertIsNotNone(fe)
        mp = fe.missing_person

        p_before = Notification.query.join(User).filter(User.role == 'police').count()
        u_before = Notification.query.filter_by(user_id=mp.reporter_id).count() if mp.reporter_id else 0
        a_before = Notification.query.join(User).filter(User.role == 'admin').count()

        img_path = mp.primary_photo
        if img_path.startswith('/'):
            img_path = img_path[1:]

        frame = cv2.imread(img_path)
        if frame is None:
            alt_path = os.path.join(self.app.config['MP_UPLOAD_FOLDER'], os.path.basename(img_path))
            frame = cv2.imread(alt_path)
        if frame is None:
            frame = np.zeros((300, 300, 3), dtype=np.uint8)
            frame[:] = (120, 150, 180)
            cv2.ellipse(frame, (150, 140), (80, 105), 0, 0, 360, (230, 215, 200), -1)

        _, jpeg = cv2.imencode('.jpg', frame)
        b64_str = base64.b64encode(jpeg.tobytes()).decode('utf-8')

        res, code = handle_webcam_scan(b64_str, location='Laptop Built-in Camera Test', camera_id=1)
        self.assertEqual(code, 200)
        self.assertTrue(res.get('success'))
        self.assertTrue(res.get('matched'))

        # Check notification delivery across portals
        p_after = Notification.query.join(User).filter(User.role == 'police').count()
        u_after = Notification.query.filter_by(user_id=mp.reporter_id).count() if mp.reporter_id else 0
        a_after = Notification.query.join(User).filter(User.role == 'admin').count()

        self.assertGreater(p_after, p_before, 'Police officer alert was not created')
        self.assertGreater(a_after, a_before, 'Admin alert was not created')
        if mp.reporter_id:
            self.assertGreater(u_after, u_before, 'Family reporter alert was not created')

if __name__ == '__main__':
    unittest.main()
