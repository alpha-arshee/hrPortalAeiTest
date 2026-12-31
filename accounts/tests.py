import json
from types import SimpleNamespace

from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse

from .utils import get_user_count, get_user_counts_data, get_user_counts_json
from .views import user_login


class LoginThemeTests(SimpleTestCase):
    @override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
    def test_anonymous_login_page_exposes_day_night_toggle(self):
        request = RequestFactory().get(reverse('accounts:login'))
        request.user = AnonymousUser()
        request._messages = []

        response = user_login(request)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="portalThemeToggle"')
        self.assertContains(response, 'Toggle day/night mode')


class UserCountTests(SimpleTestCase):
    def test_counts_users_by_status_and_role(self):
        users = [
            SimpleNamespace(is_active=True, is_resigned=False, role='employee', is_approved=True),
            SimpleNamespace(is_active=False, is_resigned=True, role='employee', is_approved=False),
            SimpleNamespace(is_active=True, is_resigned=False, role='hr_admin', is_approved=True),
            SimpleNamespace(is_active=True, is_resigned=False, role='other', is_approved=False),
        ]

        expected = {
            'total_users': 4,
            'active_users': 3,
            'resigned_users': 1,
            'hr_admin_count': 1,
            'employee_count': 2,
            'approved_users': 2,
            'pending_users': 2,
        }
        self.assertEqual(get_user_count(users), expected)
        self.assertEqual(get_user_counts_data(users), expected)

    def test_empty_user_list_returns_zero_counts(self):
        self.assertEqual(get_user_counts_data([]), {
            'total_users': 0,
            'active_users': 0,
            'resigned_users': 0,
            'hr_admin_count': 0,
            'employee_count': 0,
            'approved_users': 0,
            'pending_users': 0,
        })

    def test_json_helper_returns_counts_in_json_response(self):
        users = [
            SimpleNamespace(is_active=True, is_resigned=False, role='employee'),
        ]

        response = get_user_counts_json(users)

        self.assertEqual(response['Content-Type'], 'application/json')
        self.assertEqual(json.loads(response.content), {
            'total_users': 1,
            'active_users': 1,
            'resigned_users': 0,
            'hr_admin_count': 0,
            'employee_count': 1,
            'approved_users': 0,
            'pending_users': 1,
        })
