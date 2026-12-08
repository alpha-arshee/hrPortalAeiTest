from unittest.mock import patch

from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from accounts.models import User
from .models import AttendanceRequest
from .views import request_attendance


class RequestAttendanceTests(SimpleTestCase):
    def test_submission_marks_attendance_without_hr_review(self):
        user = User(
            username='employee',
            employee_id='123',
            first_name='Employee',
            department='Engineering',
        )
        request = RequestFactory().post(
            reverse('attendance:request_attendance'),
            {
                'request_date': '2026-12-08',
                'reason': 'Working remotely',
                'punch_time': '',
                'latitude': '12.9716',
                'longitude': '77.5946',
                'location_accuracy': '10',
            },
        )
        request.user = user

        with (
            patch.object(AttendanceRequest.objects, 'filter') as filter_requests,
            patch.object(AttendanceRequest, 'save', autospec=True) as save_request,
            patch('attendance.views.BiometricLog.objects.create') as create_log,
            patch('attendance.views.reverse_geocode', return_value=None),
            patch('attendance.views.messages.success'),
        ):
            filter_requests.return_value.first.return_value = None
            response = request_attendance(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('attendance:my_attendance_requests'))

        saved_request = save_request.call_args.args[0]
        self.assertEqual(saved_request.status, 'approved')
        self.assertIsNotNone(saved_request.punch_time)
        create_log.assert_called_once_with(
            employee_id='123',
            user=user,
            first_name='Employee',
            department='Engineering',
            punch_date=saved_request.request_date,
            punch_time=saved_request.punch_time.isoformat(),
            status='IN',
            device_id='EMPLOYEE_REQUEST',
        )
