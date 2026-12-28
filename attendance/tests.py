from datetime import date, datetime
from unittest.mock import Mock, patch

from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse
from django.utils import timezone
from django.core.management.base import CommandError
from types import SimpleNamespace

from accounts.models import User
from .forms import EmployeeAttendanceRequestForm
from .models import AuthorizedArea, BiometricLog
from .views import (
    authorizedAreaView,
    authorized_area_detail,
    delete_authorized_area,
    edit_authorized_area,
    request_attendance,
    fetch_biometric_data_view,
)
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


class FetchBiometricDataViewTests(SimpleTestCase):
    def setUp(self):
        self.request_factory = RequestFactory()
        self.user = Mock()
        self.user.is_authenticated = True
        self.user.is_hr_admin.return_value = True

    @patch('attendance.views.call_command')
    @patch('attendance.views.messages.success')
    def test_post_runs_fetch_command_and_redirects(self, success_message, call_command_mock):
        call_command_mock.side_effect = lambda name, stdout: stdout.write('Fetched 3 records')
        request = self.request_factory.post(reverse('attendance:fetch_biometric_data'))
        request.user = self.user

        response = fetch_biometric_data_view(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('attendance:hr_biometric_logs'))
        call_command_mock.assert_called_once()
        self.assertEqual(call_command_mock.call_args.args[0], 'fetch_biometric_data')
        success_message.assert_called_once_with(request, 'Fetched 3 records')

    @patch('attendance.views.call_command', side_effect=CommandError('missing credentials'))
    @patch('attendance.views.messages.error')
    def test_command_error_is_reported_and_redirects(self, error_message, call_command_mock):
        request = self.request_factory.post(reverse('attendance:fetch_biometric_data'))
        request.user = self.user

        response = fetch_biometric_data_view(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('attendance:hr_biometric_logs'))
        error_message.assert_called_once_with(
            request,
            'Biometric data fetch failed. Check the server logs for details.',
        )

    def test_get_does_not_run_fetch_command(self):
        request = self.request_factory.get(reverse('attendance:fetch_biometric_data'))
        request.user = self.user

        with patch('attendance.views.call_command') as call_command_mock:
            response = fetch_biometric_data_view(request)

        self.assertEqual(response.status_code, 405)
        call_command_mock.assert_not_called()


class AuthorizedAreaViewTests(SimpleTestCase):
    def setUp(self):
        self.request_factory = RequestFactory()
        self.user = Mock()
        self.user.is_authenticated = True
        self.user.is_hr_admin.return_value = True
        self.area = SimpleNamespace(
            id=3,
            areaName='Main Office',
            latitude=12.9,
            longitude=77.6,
            radius=150,
        )

    def make_request(self, method='get', data=None):
        request = getattr(self.request_factory, method)(
            reverse('attendance:authorized_areas_list'),
            data or {},
        )
        request.user = self.user
        return request

    def test_list_renders_authorized_areas_and_create_form(self):
        queryset = Mock()
        queryset.order_by.return_value = [self.area]

        with patch.object(AuthorizedArea.objects, 'all', return_value=queryset):
            response = authorizedAreaView(self.make_request())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Add authorized area')
        self.assertContains(response, 'Main Office')
        self.assertContains(response, reverse('attendance:authorized_area_detail', args=[3]))

    @patch('attendance.views.messages.success')
    @patch('attendance.views.AuthorizedAreaForm')
    def test_create_saves_and_redirects(self, form_class, success_message):
        form = form_class.return_value
        form.is_valid.return_value = True

        response = authorizedAreaView(self.make_request('post', {'areaName': 'New Office'}))

        form.save.assert_called_once_with()
        self.assertRedirects(response, reverse('attendance:authorized_areas_list'), fetch_redirect_response=False)
        success_message.assert_called_once()

    @patch('attendance.views.messages.success')
    @patch('attendance.views.get_object_or_404')
    def test_delete_requires_post_and_deletes_area(self, get_area, success_message):
        get_area.return_value = self.area
        get_area.return_value.delete = Mock()

        response = delete_authorized_area(self.make_request('post'), area_id=3)

        get_area.return_value.delete.assert_called_once_with()
        self.assertRedirects(response, reverse('attendance:authorized_areas_list'), fetch_redirect_response=False)
        success_message.assert_called_once()

        get_area.reset_mock()
        get_request = self.make_request()
        response = delete_authorized_area(get_request, area_id=3)
        self.assertEqual(response.status_code, 405)
        get_area.assert_not_called()

    @patch('attendance.views.messages.success')
    @patch('attendance.views.get_object_or_404')
    def test_edit_updates_and_redirects(self, get_area, success_message):
        get_area.return_value = self.area
        with patch('attendance.views.AuthorizedAreaForm') as form_class:
            form_class.return_value.is_valid.return_value = True
            response = edit_authorized_area(self.make_request('post', {'areaName': 'Updated'}), area_id=3)

        form_class.return_value.save.assert_called_once_with()
        self.assertRedirects(response, reverse('attendance:authorized_areas_list'), fetch_redirect_response=False)
        success_message.assert_called_once()

    @patch('attendance.views.get_object_or_404')
    def test_detail_shows_area_fields(self, get_area):
        get_area.return_value = self.area

        response = authorized_area_detail(self.make_request(), area_id=3)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Main Office')
        self.assertContains(response, '150 meters')
