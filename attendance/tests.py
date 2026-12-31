from datetime import date, datetime
from unittest.mock import Mock, call, patch

from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse
from django.utils import timezone
from django.core.management.base import CommandError
from types import SimpleNamespace

from accounts.models import User
from .forms import AuthorizedAreaForm, EmployeeAttendanceRequestForm
from .models import AuthorizedArea, BiometricLog
from .views import (
    authorizedAreaView,
    authorized_area_detail,
    authorized_area_location_preview,
    manage_authorized_area_users,
    update_authorized_area_user,
    delete_authorized_area,
    edit_authorized_area,
    request_attendance,
    fetch_biometric_data_view,
    _distance_between_coordinates_meters,
    _is_user_location_authorized,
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

    def test_form_rejects_invalid_coordinate_ranges(self):
        form = EmployeeAttendanceRequestForm(data={
            'latitude': '91',
            'longitude': '181',
            'location_accuracy': '10',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('latitude', form.errors)
        self.assertIn('longitude', form.errors)


class AuthorizedAreaAttendanceTests(SimpleTestCase):
    def setUp(self):
        self.request_factory = RequestFactory()
        self.user = User(username='employee', employee_id='123')
        self.user.pk = 42
        self.area = SimpleNamespace(latitude=0.0, longitude=0.0, radius=200.0)

    def test_user_location_must_be_inside_any_assigned_area_radius(self):
        another_area = SimpleNamespace(latitude=1.0, longitude=1.0, radius=200.0)
        with patch(
            'attendance.views._get_user_authorized_areas',
            return_value=[self.area, another_area],
        ):
            self.assertTrue(_is_user_location_authorized(self.user, 0.0016, 0.0))
            self.assertTrue(_is_user_location_authorized(self.user, 1.0, 1.0))
            self.assertFalse(_is_user_location_authorized(self.user, 0.002, 0.0))

    def test_distance_is_calculated_in_meters(self):
        distance = _distance_between_coordinates_meters(0.0, 0.0, 0.001, 0.0)

        self.assertAlmostEqual(distance, 111.2, places=1)

    def test_user_without_assigned_areas_can_mark_from_anywhere(self):
        with patch('attendance.views._get_user_authorized_areas', return_value=[]):
            self.assertTrue(_is_user_location_authorized(self.user, 45.0, 120.0))

    def test_outside_location_blocks_both_punch_in_and_punch_out(self):
        with patch(
            'attendance.views._get_user_authorized_areas',
            return_value=[self.area],
        ):
            for action in ('in', 'out'):
                with self.subTest(action=action):
                    request = self.request_factory.post(
                        reverse('attendance:request_attendance'),
                        {
                            'punch_action': action,
                            'latitude': '1',
                            'longitude': '1',
                            'location_accuracy': '10',
                        },
                    )
                    request.user = self.user

                    with (
                        patch.object(BiometricLog.objects, 'filter', return_value=[]),
                        patch.object(BiometricLog, 'save') as save_log,
                        patch.object(BiometricLog.objects, 'update') as update_logs,
                        patch('attendance.views.render', return_value=Mock()) as render_template,
                    ):
                        response = request_attendance(request)

                    self.assertIs(response, render_template.return_value)
                    self.assertEqual(
                        render_template.call_args.args[2]['location_authorization_error'],
                        'Your current location is outside the authorized areas assigned to your account.',
                    )
                    save_log.assert_not_called()
                    update_logs.assert_not_called()

    def test_punch_in_within_assigned_area_radius_is_saved(self):
        request = self.request_factory.post(
            reverse('attendance:request_attendance'),
            {
                'punch_action': 'in',
                'latitude': '0.0016',
                'longitude': '0',
                'location_accuracy': '10',
            },
        )
        request.user = self.user

        with (
            patch('attendance.views._get_user_authorized_areas', return_value=[self.area]),
            patch.object(BiometricLog.objects, 'filter', return_value=[]),
            patch.object(BiometricLog, 'save', autospec=True) as save_log,
            patch('attendance.views.reverse_geocode', return_value=None),
            patch('attendance.views.messages.success'),
            patch('attendance.views.timezone.localdate', return_value=date(2026, 12, 8)),
        ):
            response = request_attendance(request)

        self.assertRedirects(
            response,
            reverse('attendance:my_attendance_requests'),
            fetch_redirect_response=False,
        )
        saved_log = save_log.call_args.args[0]
        self.assertEqual(saved_log.latitude, 0.0016)
        self.assertEqual(saved_log.longitude, 0.0)
        self.assertEqual(saved_log.location_accuracy, 10.0)


class AuthorizedAreaFormTests(SimpleTestCase):
    def test_coordinate_fields_are_text_inputs_with_decimal_keyboards(self):
        form = AuthorizedAreaForm()

        for field_name in ('latitude', 'longitude'):
            widget = form.fields[field_name].widget
            self.assertEqual(widget.input_type, 'text')
            self.assertEqual(widget.attrs['inputmode'], 'decimal')

    @patch('attendance.forms.connections')
    def test_duplicate_area_name_is_checked_directly_in_mongodb(self, connections):
        collection = Mock()
        collection.find_one.side_effect = [{'_id': 'existing-area'}, None]
        connection = Mock()
        connection.connection = {'attendance_authorizedarea': collection}
        connections.__getitem__.return_value = connection

        form = AuthorizedAreaForm(data={
            'areaName': 'Main Office',
            'latitude': '12.9',
            'longitude': '77.6',
            'radius': '150',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('already exists', form.errors['areaName'][0])
        connection.ensure_connection.assert_called_once_with()
        collection.find_one.assert_has_calls([
            call({'areaName': 'Main Office'}, {'_id': 1}),
            call({'latitude': 12.9, 'longitude': 77.6}, {'_id': 1}),
        ])

    @patch('attendance.forms.connections')
    def test_duplicate_coordinate_pair_is_rejected(self, connections):
        collection = Mock()
        collection.find_one.side_effect = [None, {'_id': 'existing-area'}]
        connection = Mock()
        connection.connection = {'attendance_authorizedarea': collection}
        connections.__getitem__.return_value = connection

        form = AuthorizedAreaForm(data={
            'areaName': 'Second Office',
            'latitude': '12.9',
            'longitude': '77.6',
            'radius': '150',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('these coordinates', form.errors['latitude'][0])
        self.assertIn('these coordinates', form.errors['longitude'][0])
        collection.find_one.assert_has_calls([
            call({'areaName': 'Second Office'}, {'_id': 1}),
            call(
                {'latitude': 12.9, 'longitude': 77.6},
                {'_id': 1},
            ),
        ])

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
            location_address='Main Street, Example City',
            save=Mock(),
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
        self.assertContains(response, 'id="authorized-area-map"')
        self.assertContains(response, 'Use my current location')
        self.assertContains(response, 'Saved areas')
        rendered_content = response.content.decode()
        self.assertLess(rendered_content.index('Add authorized area'), rendered_content.index('Choose location on map'))
        self.assertGreater(rendered_content.index('Saved areas'), rendered_content.index('Choose location on map'))
        self.assertContains(response, 'Main Office')
        self.assertContains(response, 'Main Street, Example City')
        self.assertContains(response, reverse('attendance:authorized_area_detail', args=[3]))
        self.assertContains(response, reverse('attendance:manage_authorized_area_users', args=[3]))

    def test_list_renders_area_without_id_without_reversing_action_urls(self):
        area_without_id = SimpleNamespace(
            id=None,
            areaName='Legacy Office',
            latitude=12.9,
            longitude=77.6,
            radius=150,
            location_address='Legacy Street',
        )
        queryset = Mock()
        queryset.order_by.return_value = [area_without_id]

        with patch.object(AuthorizedArea.objects, 'all', return_value=queryset):
            response = authorizedAreaView(self.make_request())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Legacy Office')
        self.assertContains(response, 'Actions unavailable: area has no ID.')

    @patch('attendance.views.reverse_geocode', return_value={'full_address': 'New Street, Example City'})
    @patch('attendance.views.messages.success')
    @patch('attendance.views.AuthorizedAreaForm')
    def test_create_saves_geocoded_location_and_redirects(self, form_class, success_message, reverse_geocode):
        form = form_class.return_value
        form.is_valid.return_value = True
        area = Mock(latitude=12.9, longitude=77.6)
        form.save.return_value = area

        response = authorizedAreaView(self.make_request('post', {'areaName': 'New Office'}))

        form.save.assert_called_once_with(commit=False)
        reverse_geocode.assert_called_once_with(12.9, 77.6)
        self.assertEqual(area.location_address, 'New Street, Example City')
        area.save.assert_called_once_with()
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

    @patch('attendance.views.reverse_geocode', return_value={'full_address': 'Updated Street, Example City'})
    @patch('attendance.views.messages.success')
    @patch('attendance.views.get_object_or_404')
    def test_edit_updates_location_and_redirects(self, get_area, success_message, reverse_geocode):
        get_area.return_value = self.area
        with patch('attendance.views.AuthorizedAreaForm') as form_class:
            form_class.return_value.is_valid.return_value = True
            form_class.return_value.save.return_value = self.area
            response = edit_authorized_area(self.make_request('post', {'areaName': 'Updated'}), area_id=3)

        form_class.return_value.save.assert_called_once_with(commit=False)
        reverse_geocode.assert_called_once_with(12.9, 77.6)
        self.assertEqual(self.area.location_address, 'Updated Street, Example City')
        self.assertRedirects(response, reverse('attendance:authorized_areas_list'), fetch_redirect_response=False)
        success_message.assert_called_once()

    @patch('attendance.views.get_object_or_404')
    def test_detail_shows_area_fields(self, get_area):
        get_area.return_value = self.area

        response = authorized_area_detail(self.make_request(), area_id=3)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Main Office')
        self.assertContains(response, '150 meters')
        self.assertContains(response, 'Main Street, Example City')

    @patch('attendance.views.reverse_geocode', return_value={'full_address': 'Resolved Street'})
    def test_location_preview_returns_reverse_geocoded_address(self, reverse_geocode):
        request = self.request_factory.get(
            reverse('attendance:authorized_area_location_preview'),
            {'latitude': '12.9', 'longitude': '77.6'},
        )
        request.user = self.user

        response = authorized_area_location_preview(request)

        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {'address': 'Resolved Street'})
        reverse_geocode.assert_called_once_with(12.9, 77.6)

    @patch('attendance.views.reverse_geocode')
    def test_location_preview_rejects_out_of_range_coordinates(self, reverse_geocode):
        request = self.request_factory.get(
            reverse('attendance:authorized_area_location_preview'),
            {'latitude': '91', 'longitude': '77.6'},
        )
        request.user = self.user

        response = authorized_area_location_preview(request)

        self.assertEqual(response.status_code, 400)
        reverse_geocode.assert_not_called()

    @patch('attendance.views.get_object_or_404')
    def test_manage_users_lists_users_and_assignment_status(self, get_area):
        employee = SimpleNamespace(
            id=11,
            pk=11,
            username='employee1',
            first_name='Employee',
            last_name='One',
            employee_id='1001',
            get_full_name=lambda: 'Employee One',
            get_role_display=lambda: 'Employee',
        )
        self.area.users = Mock()
        self.area.users.values_list.return_value = [11]
        get_area.return_value = self.area

        queryset = Mock()
        queryset.order_by.return_value = [employee]
        with patch.object(User.objects, 'all', return_value=queryset) as users_query:
            response = manage_authorized_area_users(self.make_request(), area_id=3)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Employee One')
        self.assertContains(response, 'Assigned')
        self.assertContains(response, 'Remove')
        users_query.assert_called_once_with()

    @patch('attendance.views.messages.success')
    @patch('attendance.views.get_object_or_404')
    def test_update_user_adds_or_removes_assignment(self, get_object, success_message):
        employee = SimpleNamespace(id=11, username='employee1')
        self.area.users = Mock()
        get_object.side_effect = [self.area, employee]

        response = update_authorized_area_user(
            self.make_request('post', {'action': 'add'}),
            area_id=3,
            user_id=11,
        )

        self.area.users.add.assert_called_once_with(employee)
        self.assertRedirects(
            response,
            reverse('attendance:manage_authorized_area_users', args=[3]),
            fetch_redirect_response=False,
        )
        success_message.assert_called_once()

        self.area.users.add.reset_mock()
        self.area.users.remove.reset_mock()
        get_object.side_effect = [self.area, employee]

        response = update_authorized_area_user(
            self.make_request('post', {'action': 'remove'}),
            area_id=3,
            user_id=11,
        )

        self.area.users.remove.assert_called_once_with(employee)
        self.assertRedirects(
            response,
            reverse('attendance:manage_authorized_area_users', args=[3]),
            fetch_redirect_response=False,
        )
