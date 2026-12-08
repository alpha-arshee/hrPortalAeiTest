from datetime import date
from unittest.mock import patch

from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from accounts.models import User
from .forms import EmployeeAttendanceRequestForm
from .models import BiometricLog
from .views import request_attendance


class RequestAttendanceTests(SimpleTestCase):
    def test_form_rejects_location_accuracy_over_100_meters(self):
        form = EmployeeAttendanceRequestForm(data={
            'latitude': '12.9716',
            'longitude': '77.5946',
            'location_accuracy': '159',
        })

        self.assertNotIn('punch_date', form.fields)
        self.assertFalse(form.is_valid())
        self.assertIn('100 meters', form.errors['location_accuracy'][0])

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
                'punch_date': '2026-12-01',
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
            patch('attendance.views.timezone.localdate', return_value=date(2026, 12, 8)),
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
        self.assertIsNone(saved_log.hr_reason)
        self.assertEqual(saved_log.latitude, 12.9716)
        self.assertEqual(saved_log.longitude, 77.5946)
        self.assertEqual(saved_log.device_id, 'EMPLOYEE_REQUEST')
