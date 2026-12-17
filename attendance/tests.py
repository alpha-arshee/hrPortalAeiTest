from datetime import date, datetime
from unittest.mock import Mock, patch

from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from .forms import EmployeeAttendanceRequestForm
from .models import BiometricLog
from .views import request_attendance
from .middleware import close_expired_employee_punches


class RequestAttendanceTests(SimpleTestCase):
    def test_form_rejects_location_accuracy_over_300_meters(self):
        form = EmployeeAttendanceRequestForm(data={
            'latitude': '12.9716',
            'longitude': '77.5946',
            'location_accuracy': '301',
        })

        self.assertNotIn('punch_date', form.fields)
        self.assertFalse(form.is_valid())
        self.assertIn('300 meters', form.errors['location_accuracy'][0])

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
                'punch_action': 'in',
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
            filter_logs.return_value = []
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

    def test_punch_out_updates_todays_punch_in_log(self):
        user = User(
            username='employee',
            employee_id='123',
            first_name='Employee',
            department='Engineering',
        )
        punch_in = BiometricLog(
            pk=5,
            user=user,
            employee_id='123',
            punch_date=date(2026, 12, 8),
            punch_time='17:25:00',
            status='IN',
            device_id='EMPLOYEE_REQUEST',
        )
        today_logs = [punch_in]
        update_query = Mock()
        request = RequestFactory().post(
            reverse('attendance:request_attendance'),
            {
                'punch_action': 'out',
                'latitude': '12.9716',
                'longitude': '77.5946',
                'location_accuracy': '10',
            },
        )
        request.user = user
        fixed_now = timezone.make_aware(datetime(2026, 12, 8, 17, 30))

        with (
            patch.object(
                BiometricLog.objects,
                'filter',
                side_effect=[today_logs, update_query],
            ) as filter_logs,
            patch.object(BiometricLog, 'save', autospec=True),
            patch(
                'attendance.views.reverse_geocode',
                return_value={'full_address': 'Office'},
            ),
            patch('attendance.views.messages.success'),
            patch('attendance.views.timezone.localdate', return_value=date(2026, 12, 8)),
            patch('attendance.views.timezone.localtime', return_value=fixed_now),
        ):
            update_query.filter.return_value.update.return_value = 1
            response = request_attendance(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('attendance:my_attendance_requests'))
        self.assertEqual(punch_in.punch_out_time, '17:30:00')
        self.assertEqual(punch_in.punch_out_date, date(2026, 12, 8))
        filter_logs.assert_called_with(pk=5)
        update_query.filter.return_value.update.assert_called_once_with(
            punch_out_time='17:30:00',
            punch_out_date=date(2026, 12, 8),
            punch_out_latitude=12.9716,
            punch_out_longitude=77.5946,
            punch_out_location_accuracy=10.0,
            punch_out_location_address='Office',
        )

    def test_punch_out_is_rejected_before_five_minutes(self):
        user = User(username='employee', employee_id='123')
        punch_in = BiometricLog(
            pk=6,
            employee_id='123',
            punch_date=date(2026, 12, 8),
            punch_time='17:25:01',
            status='IN',
            device_id='EMPLOYEE_REQUEST',
        )
        request = RequestFactory().post(
            reverse('attendance:request_attendance'),
            {
                'punch_action': 'out',
                'latitude': '12.9716',
                'longitude': '77.5946',
                'location_accuracy': '10',
            },
        )
        request.user = user
        fixed_now = timezone.make_aware(datetime(2026, 12, 8, 17, 30))

        with (
            patch.object(BiometricLog.objects, 'filter', return_value=[punch_in]),
            patch('attendance.views.messages.warning') as warning_message,
            patch('attendance.views.timezone.localdate', return_value=date(2026, 12, 8)),
            patch('attendance.views.timezone.localtime', return_value=fixed_now),
        ):
            response = request_attendance(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('attendance:request_attendance'))
        warning_message.assert_called_once_with(
            request,
            "Punch Out is available 5 minutes after Punch In.",
        )

    def test_punch_out_rejects_check_in_from_another_source(self):
        user = User(username='employee', employee_id='123')
        biometric_check_in = BiometricLog(
            pk=7,
            employee_id='123',
            punch_date=date(2026, 12, 8),
            punch_time='09:00:00',
            status='IN',
            device_id='BIOMETRIC_DEVICE',
        )
        request = RequestFactory().post(
            reverse('attendance:request_attendance'),
            {
                'punch_action': 'out',
                'latitude': '12.9716',
                'longitude': '77.5946',
                'location_accuracy': '10',
            },
        )
        request.user = user

        with (
            patch.object(BiometricLog.objects, 'filter', return_value=[biometric_check_in]),
            patch('attendance.views.messages.warning') as warning_message,
            patch('attendance.views.timezone.localdate', return_value=date(2026, 12, 8)),
        ):
            response = request_attendance(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('attendance:request_attendance'))
        warning_message.assert_called_once_with(
            request,
            "Punch Out is only available for a Punch In recorded from this page.",
        )

    def test_expired_punch_uses_eight_hours_after_punch_in(self):
        attendance_log = BiometricLog(
            pk=9,
            employee_id='123',
            punch_date=date(2026, 12, 8),
            punch_time='09:00:00',
            status='IN',
            device_id='EMPLOYEE_REQUEST',
        )
        candidates = Mock()
        update_query = Mock()
        now = timezone.make_aware(datetime(2026, 12, 8, 21, 0))

        with patch.object(
            BiometricLog.objects,
            'filter',
            side_effect=[candidates, update_query],
        ):
            candidates.filter.return_value = candidates
            candidates.iterator.return_value = [attendance_log]
            update_query.filter.return_value.update.return_value = 1
            close_expired_employee_punches(now=now)

        update_query.filter.return_value.update.assert_called_once_with(
            punch_out_time='17:00:00',
            punch_out_date=date(2026, 12, 8),
        )
