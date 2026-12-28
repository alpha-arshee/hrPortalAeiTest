from django.http import JsonResponse

from .models import User


def get_user_count(users=None):
    """Return user totals by account status and role as JSON-serializable data.

    ``total_users`` includes every supplied user. Role counts are totals for
    each role, while status and approval counts are based on their respective
    user fields.
    """
    if users is None:
        users = User.objects.all()

    counts = {
        'total_users': 0,
        'active_users': 0,
        'resigned_users': 0,
        'hr_admin_count': 0,
        'employee_count': 0,
        'approved_users': 0,
        'pending_users': 0,
    }

    for user in users:
        is_active = getattr(user, 'is_active', False)
        is_approved = getattr(user, 'is_approved', False)
        role = getattr(user, 'role', None)

        counts['total_users'] += 1
        if is_active:
            counts['active_users'] += 1
        if getattr(user, 'is_resigned', False):
            counts['resigned_users'] += 1
        if is_approved:
            counts['approved_users'] += 1
        else:
            counts['pending_users'] += 1
        if role == 'hr_admin':
            counts['hr_admin_count'] += 1
        elif role == 'employee':
            counts['employee_count'] += 1

    return counts


def get_user_counts_data(users=None):
    """Backward-compatible alias returning user counts as a dictionary."""
    return get_user_count(users)


def get_user_counts_json(users=None):
    """Return user counts as a Django JSON response."""
    return JsonResponse(get_user_count(users))
