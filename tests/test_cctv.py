import unittest
import base64
import numpy as np
import cv2
from app import create_app
from app.models import db, User, CctvCamera
from app.cctv.camera_stream import CameraStreamManager
from app.utils.db_seed import seed_database

class TestCctvStreamManager(unittest.TestCase):
    def setUp(self):
        self.manager = CameraStreamManager()
        self.app = create_app('testing')
        self.app_context = self.app.app_context()
        self.app_context.push()
        seed_database(self.app)
        if not User.query.filter_by(email='citizen.cctv@example.com').first():
            cit = User(full_name='Citizen Test', email='citizen.cctv@example.com', role='user', is_active=True)
            cit.set_password('Pass123!')
            pol = User(full_name='Officer Test', email='officer.cctv@police.gov', role='police', is_active=True)
            pol.set_password('Pass123!')
            db.session.add_all([cit, pol])
            db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def test_camera_connection_invalid_url(self):
        connected, msg, res, fps = self.manager.test_connection("rtsp://invalid-non-existent-host:554/stream")
        self.assertFalse(connected)

    def test_simulated_frame_generation(self):
        cam = CctvCamera(
            id=99,
            camera_code='TEST-CAM-99',
            camera_name='Test Security Node',
            location_name='Test Concourse',
            status='Online'
        )
        frame = self.manager._generate_simulated_frame(cam)
        self.assertIsNotNone(frame)
        self.assertEqual(frame.shape[0], 480)
        self.assertEqual(frame.shape[1], 640)

    def test_scan_webcam_frame_endpoint(self):
        # Create a synthetic image
        img = np.zeros((300, 300, 3), dtype=np.uint8)
        img[:] = (120, 150, 180)
        cv2.ellipse(img, (150, 140), (80, 105), 0, 0, 360, (230, 215, 200), -1)
        _, jpeg = cv2.imencode('.jpg', img)
        b64_str = "data:image/jpeg;base64," + base64.b64encode(jpeg.tobytes()).decode('utf-8')

        res = self.client.post('/cctv/scan-webcam-frame', json={
            'image': b64_str,
            'location': 'Test Laptop Built-in Camera',
            'camera_id': 1
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data['success'])
        self.assertIn('faces_detected', data)
        self.assertIn('boxes', data)

    def test_persistent_laptop_camera_lifecycle_across_navigation(self):
        # 1. Citizen cannot hijack police laptop camera feed
        self.client.post('/login', data={
            'identifier': 'citizen.cctv@example.com',
            'password': 'Pass123!'
        }, follow_redirects=True)
        cit_resp = self.client.get('/cctv/laptop-camera/status')
        self.assertEqual(cit_resp.status_code, 200)
        self.assertFalse(cit_resp.get_json()['active'])

        # 2. Officer logs in and activates persistent laptop camera
        self.client.get('/logout', follow_redirects=True)
        self.client.post('/login', data={
            'identifier': 'officer.cctv@police.gov',
            'password': 'Pass123!'
        }, follow_redirects=True)

        start_res = self.client.post('/cctv/laptop-camera/start', json={
            'device_index': 0,
            'location': 'Headquarters Front Desk'
        })
        self.assertEqual(start_res.status_code, 200)
        start_data = start_res.get_json()
        self.assertTrue(start_data['success'])
        self.assertEqual(start_data['stream_url'], '/cctv/laptop-camera/stream')

        try:
            # 3. Navigating across different pages must NOT deactivate laptop camera
            for route in ('/police/dashboard', '/police/ai-alerts', '/police/cases', '/police/cctv-monitor'):
                page_res = self.client.get(route)
                self.assertEqual(page_res.status_code, 200)
                st_res = self.client.get('/cctv/laptop-camera/status').get_json()
                self.assertTrue(st_res['active'], f"Camera deactivated after visiting {route}")
                self.assertEqual(st_res['location_name'], 'Headquarters Front Desk')
        finally:
            # 4. Only explicit deactivation stops persistent camera
            stop_res = self.client.post('/cctv/laptop-camera/stop')
            self.assertEqual(stop_res.status_code, 200)
            self.assertTrue(stop_res.get_json()['success'])
            final_st = self.client.get('/cctv/laptop-camera/status').get_json()
            self.assertFalse(final_st['active'])

if __name__ == '__main__':
    unittest.main()
