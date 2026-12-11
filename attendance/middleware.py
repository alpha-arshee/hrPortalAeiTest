# attendance/middleware.py
import threading
import logging
from datetime import datetime, time as dtime, timedelta
from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from django.core.management import call_command
from attendance.models import BiometricLog, BiometricSyncStatus

logger = logging.getLogger(__name__)


def close_expired_employee_punches(now=None):
    """Close employee-requested punches after 12 hours, using an 8-hour shift."""
    now = timezone.localtime(now or timezone.now())
    cutoff = now - timedelta(hours=12)
    candidates = BiometricLog.objects.filter(
        device_id='EMPLOYEE_REQUEST',
        status='IN',
        punch_date__lte=cutoff.date(),
    ).filter(Q(punch_out_time__isnull=True) | Q(punch_out_time=''))

    for attendance_log in candidates.iterator():
        try:
            punch_time = dtime.fromisoformat(attendance_log.punch_time)
            punch_in = timezone.make_aware(
                datetime.combine(attendance_log.punch_date, punch_time),
                timezone.get_current_timezone(),
            )
        except (TypeError, ValueError):
            logger.warning(
                'Skipping automatic punch-out for attendance log %s with invalid punch-in data',
                attendance_log.pk,
            )
            continue

        if punch_in > cutoff:
            continue

        punch_out = punch_in + timedelta(hours=8)
        BiometricLog.objects.filter(
            pk=attendance_log.pk,
            status='IN',
        ).filter(
            Q(punch_out_time__isnull=True) | Q(punch_out_time='')
        ).update(
            punch_out_time=punch_out.time().isoformat(timespec='seconds'),
            punch_out_date=punch_out.date(),
        )


class BiometricDailySyncMiddleware:
    """
    Fires fetch_biometric_data once per day, on the first request that
    arrives at/after RUN_BIOMETRIC_AFTER_TIME. No external scheduler needed.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            close_expired_employee_punches()
        except Exception:
            logger.exception('Automatic employee punch-out check failed')
        self._maybe_trigger_sync()
        return self.get_response(request)

    def _maybe_trigger_sync(self):
        if not getattr(settings, 'RUN_BIOMETRIC_ON_LOGIN', False):
            return

        now = timezone.localtime()
        trigger_time = getattr(settings, 'RUN_BIOMETRIC_AFTER_TIME', dtime(13, 0))
        if now.time() < trigger_time:
            return

        try:
            BiometricSyncStatus.objects.get_or_create(id=1)
            # Atomic compare-and-swap: only the request that actually
            # changes last_run_date "wins" and gets to trigger the job.
            claimed = BiometricSyncStatus.objects.filter(
                id=1
            ).exclude(last_run_date=now.date()).update(last_run_date=now.date())

            if claimed:
                threading.Thread(target=self._run_fetch, daemon=True).start()
        except Exception:
            logger.exception('Biometric daily sync check failed')

    @staticmethod
    def _run_fetch():
        try:
            call_command('fetch_biometric_data')
        except Exception:
            logger.exception('fetch_biometric_data failed during scheduled trigger')