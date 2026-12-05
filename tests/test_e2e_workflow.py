import unittest
import io
from PIL import Image
from app import create_app
from app.models import db, User, MissingPerson, Case, AiMatchResult

class TestEndToEndWorkflow(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()

            # Citizen
            citizen = User(full_name='Citizen Tester', email='citizen.tester@example.com', role='user', is_active=True)
            citizen.set_password('UserPassword123!')

            # Admin
            admin = User(full_name='Admin Tester', email='admin.tester@example.com', role='admin', is_active=True)
            admin.set_password('AdminPassword123!')

            # Police
            police = User(full_name='Officer Tester', email='officer.tester@police.gov', role='police', is_active=True)
            police.set_password('PolicePassword123!')

            db.session.add_all([citizen, admin, police])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_full_missing_person_lifecycle(self):
        # 1. Citizen logs in
        login_res = self.client.post('/login', data={
            'identifier': 'citizen.tester@example.com',
            'password': 'UserPassword123!'
        }, follow_redirects=True)
        self.assertEqual(login_res.status_code, 200)

        # 2. Citizen files report with photo
        img = Image.new('RGB', (120, 120), color=(60, 90, 140))
        img_io = io.BytesIO()
        img.save(img_io, 'JPEG')
        img_io.seek(0)

        post_data = {
            'full_name': 'Evelyn Reed',
            'age': '29',
            'gender': 'Female',
            'height': '170 cm',
            'weight': '60 kg',
            'blood_group': 'B+',
            'physical_appearance': 'Dark shoulder-length hair',
            'identification_marks': 'Small scar on chin',
            'last_seen_location': 'Brooklyn Promenade',
            'last_seen_date': '2026-11-20',
            'clothing_description': 'Yellow sweater, blue jeans',
            'relationship': 'Sister',
            'photograph': (img_io, 'evelyn.jpg')
        }
        res = self.client.post('/user/report-missing', data=post_data, content_type='multipart/form-data', follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        with self.app.app_context():
            evelyn = MissingPerson.query.filter_by(full_name='Evelyn Reed').first()
            self.assertIsNotNone(evelyn)
            self.assertEqual(evelyn.status, 'Pending')
            self.assertEqual(len(evelyn.embeddings), 1)
            evelyn_id = evelyn.id
            case_num = evelyn.case_number

        # 3. Citizen tracks case
        res_track = self.client.get(f'/user/track-case?case_number={case_num}')
        self.assertEqual(res_track.status_code, 200)
        self.assertIn(b'Evelyn Reed', res_track.data)

        # 4. Admin logs in and approves report
        self.client.get('/logout', follow_redirects=True)
        self.client.post('/login', data={
            'identifier': 'admin.tester@example.com',
            'password': 'AdminPassword123!'
        }, follow_redirects=True)

        res_app = self.client.post('/admin/missing-persons', data={
            'action': 'approve',
            'mp_id': evelyn_id
        }, follow_redirects=True)
        self.assertEqual(res_app.status_code, 200)

        with self.app.app_context():
            evelyn_updated = db.session.get(MissingPerson, evelyn_id)
            self.assertEqual(evelyn_updated.status, 'Active')
            self.assertEqual(evelyn_updated.case.status, 'Active')

        # 5. Police officer checks found person
        self.client.get('/logout', follow_redirects=True)
        self.client.post('/login', data={
            'identifier': 'officer.tester@police.gov',
            'password': 'PolicePassword123!'
        }, follow_redirects=True)

        img_io2 = io.BytesIO()
        img.save(img_io2, 'JPEG')
        img_io2.seek(0)
        res_found = self.client.post('/police/found-person', data={
            'found_photo': (img_io2, 'found_evelyn.jpg')
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertEqual(res_found.status_code, 200)

if __name__ == '__main__':
    unittest.main()
