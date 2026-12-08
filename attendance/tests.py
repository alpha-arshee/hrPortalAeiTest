from unittest.mock import patch

from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from accounts.models import User
from .models import BiometricLog
from .views import request_attendance


class RequestAttendanceTests(SimpleTestCase):
    def test_submission_saves_attendance_directly_to_biometric_log(self):
        user = User(
            username='employee',
            employee_id='123',
            first_name='Employee',
            department='Engineering',
        )
        request = RequestFactory().post(
            reverse('attendance:request_attendance'),
            {
                'punch_date': '2026-12-08',
                'hr_reason': 'Working remotely',
                'punch_time': '',
                'latitude': '12.9716',
                'longitude': '77.5946',
                'location_accuracy': '10',
            },
        )
        request.user = user

        with (
            patch.object(BiometricLog.objects, 'filter') as filter_logs,
            patch.object(BiometricLog, 'save', autospec=True) as save_log,
            patch('attendance.views.reverse_geocode', return_value=None),
            patch('attendance.views.messages.success'),
        ):
            filter_logs.return_value.first.return_value = None
            response = request_attendance(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('attendance:my_attendance_requests'))

        saved_log = save_log.call_args.args[0]
        self.assertEqual(saved_log.employee_id, '123')
        self.assertEqual(saved_log.user, user)
        self.assertEqual(saved_log.punch_date.isoformat(), '2026-12-08')
        self.assertIsNotNone(saved_log.punch_time)
        self.assertEqual(saved_log.status, 'IN')
        self.assertEqual(saved_log.hr_reason, 'Working remotely')
        self.assertEqual(saved_log.latitude, 12.9716)
        self.assertEqual(saved_log.longitude, 77.5946)
        self.assertEqual(saved_log.device_id, 'EMPLOYEE_REQUEST')
