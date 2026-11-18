from celery import shared_task


@shared_task
def send_verification_email_task(user_id: int) -> None:
    from django.contrib.auth import get_user_model

    from notifications.services import send_verification_email

    user = get_user_model().objects.filter(pk=user_id).first()
    if user:
        send_verification_email(user)


@shared_task
def send_password_reset_email_task(user_id: int) -> None:
    from django.contrib.auth import get_user_model

    from notifications.services import send_password_reset_email

    user = get_user_model().objects.filter(pk=user_id).first()
    if user:
        send_password_reset_email(user)


@shared_task
def send_registration_pending_email_task(user_id: int) -> None:
    from django.contrib.auth import get_user_model

    from notifications.services import send_registration_pending_email

    user = get_user_model().objects.filter(pk=user_id).first()
    if user:
        send_registration_pending_email(user)


@shared_task
def send_registration_approved_email_task(user_id: int) -> None:
    from django.contrib.auth import get_user_model

    from notifications.services import send_registration_approved_email

    user = get_user_model().objects.filter(pk=user_id).first()
    if user:
        send_registration_approved_email(user)


@shared_task
def send_registration_rejected_email_task(user_id: int) -> None:
    from django.contrib.auth import get_user_model

    from notifications.services import send_registration_rejected_email

    user = get_user_model().objects.filter(pk=user_id).first()
    if user:
        send_registration_rejected_email(user)


@shared_task
def notify_admins_new_registration_task(application_id: int) -> None:
    from notifications.services import notify_admins_new_registration

    notify_admins_new_registration(application_id)


@shared_task
def notify_comment_task(recipient_id: int, actor_id: int, activity_id: int, activity_title: str) -> None:
    from notifications.services import notify_comment

    notify_comment(
        recipient_id=recipient_id,
        actor_id=actor_id,
        activity_id=activity_id,
        activity_title=activity_title,
    )


@shared_task
def notify_reaction_task(
    recipient_id: int, actor_id: int, activity_id: int, activity_title: str, emoji: str,
) -> None:
    from notifications.services import notify_reaction

    notify_reaction(
        recipient_id=recipient_id,
        actor_id=actor_id,
        activity_id=activity_id,
        activity_title=activity_title,
        emoji=emoji,
    )


@shared_task
def notify_follow_request_task(recipient_id: int, actor_id: int) -> None:
    from notifications.services import notify_follow_request

    notify_follow_request(recipient_id=recipient_id, actor_id=actor_id)


@shared_task
def notify_new_follower_task(recipient_id: int, actor_id: int) -> None:
    from notifications.services import notify_new_follower

    notify_new_follower(recipient_id=recipient_id, actor_id=actor_id)


@shared_task
def notify_follow_accepted_task(recipient_id: int, actor_id: int) -> None:
    from notifications.services import notify_follow_accepted

    notify_follow_accepted(recipient_id=recipient_id, actor_id=actor_id)
