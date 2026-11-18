from __future__ import annotations

from django.utils import timezone

from profiles.models import RegistrationApplication


def approve_application(*, application: RegistrationApplication, reviewer) -> RegistrationApplication:
    if application.status == RegistrationApplication.Status.APPROVED and application.user.is_active:
        return application

    user = application.user
    user.is_active = True
    user.email_verified = True
    user.save(update_fields=['is_active', 'email_verified'])

    application.status = RegistrationApplication.Status.APPROVED
    application.reviewed_at = timezone.now()
    application.reviewed_by = reviewer
    application.save(update_fields=['status', 'reviewed_at', 'reviewed_by'])

    from notifications.tasks import send_registration_approved_email_task

    send_registration_approved_email_task.delay(user.pk)
    return application


def reject_application(*, application: RegistrationApplication, reviewer) -> RegistrationApplication:
    if application.status == RegistrationApplication.Status.REJECTED:
        return application

    user = application.user
    # Keep inactive; do not change email_verified.
    if user.is_active:
        user.is_active = False
        user.save(update_fields=['is_active'])

    application.status = RegistrationApplication.Status.REJECTED
    application.reviewed_at = timezone.now()
    application.reviewed_by = reviewer
    application.save(update_fields=['status', 'reviewed_at', 'reviewed_by'])

    from notifications.tasks import send_registration_rejected_email_task

    send_registration_rejected_email_task.delay(user.pk)
    return application
