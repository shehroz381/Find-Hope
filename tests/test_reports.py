import unittest
from datetime import date
from app import create_app
from app.models import db, User, MissingPerson, Case
from app.services.case_service import CaseService

class TestReportsAndCases(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()
            # Create a user
            user = User(full_name='Test Reporter', email='reporter@example.com', role='user')
            user.set_password('Password123!')
            db.session.add(user)
            db.session.commit()
            self.user_id = user.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_case_number_generation(self):
        with self.app.app_context():
            case_no = CaseService.generate_case_number()
            self.assertTrue(case_no.startswith('MP-'))

    def test_missing_person_model_creation(self):
        with self.app.app_context():
            mp = MissingPerson(
                case_number='MP-2026-9999',
                reporter_id=self.user_id,
                full_name='Alice Smith',
                age=22,
                gender='Female',
                last_seen_location='Central Park North',
                last_seen_date=date(2026, 11, 20),
                status='Pending'
            )
            db.session.add(mp)
            db.session.flush()

            case = Case(case_number=mp.case_number, missing_person_id=mp.id, status='Pending')
            db.session.add(case)
            db.session.commit()

            fetched = MissingPerson.query.filter_by(case_number='MP-2026-9999').first()
            self.assertIsNotNone(fetched)
            self.assertEqual(fetched.full_name, 'Alice Smith')
            self.assertEqual(fetched.case.status, 'Pending')

if __name__ == '__main__':
    unittest.main()
