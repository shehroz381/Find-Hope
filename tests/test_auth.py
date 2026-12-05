import unittest
from app import create_app
from app.models import db, User

class TestAuthentication(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_user_registration_and_login(self):
        # 1. Register
        res = self.client.post('/register', data={
            'full_name': 'Test Citizen',
            'email': 'citizen@example.com',
            'phone': '1234567890',
            'password': 'SecurePassword123!',
            'confirm_password': 'SecurePassword123!',
            'address': '123 Main St'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        with self.app.app_context():
            user = User.query.filter_by(email='citizen@example.com').first()
            self.assertIsNotNone(user)
            self.assertEqual(user.role, 'user')
            self.assertTrue(user.check_password('SecurePassword123!'))

        # 2. Login
        login_res = self.client.post('/login', data={
            'identifier': 'citizen@example.com',
            'password': 'SecurePassword123!'
        }, follow_redirects=True)
        self.assertEqual(login_res.status_code, 200)

    def test_password_mismatch_fails(self):
        res = self.client.post('/register', data={
            'full_name': 'Test Citizen',
            'email': 'mismatch@example.com',
            'password': 'Password123!',
            'confirm_password': 'WrongPassword123!'
        }, follow_redirects=True)
        self.assertIn(b'Passwords do not match', res.data)

if __name__ == '__main__':
    unittest.main()
