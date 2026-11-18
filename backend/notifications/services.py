from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from notifications.tokens import email_verify_token_generator, password_reset_token_generator
from notifications.urls_helpers import admin_url, spa_url

User = get_user_model()

KIND_COMMENT = 'comment'
KIND_REACTION = 'reaction'
KIND_FOLLOW_REQUEST = 'follow_request'
KIND_NEW_FOLLOWER = 'new_follower'

KIND_PREF_FIELD = {
    KIND_COMMENT: 'notify_comment',
    KIND_REACTION: 'notify_reaction',
    KIND_FOLLOW_REQUEST: 'notify_follow_request',
    KIND_NEW_FOLLOWER: 'notify_new_follower',
}


def should_notify(user, kind: str) -> bool:
    if user is None or not getattr(user, 'is_active', False):
        return False
    if not getattr(user, 'email', None):
        return False
    if not getattr(user, 'email_verified', False):
        return False
    if not getattr(user, 'email_notifications_enabled', False):
        return False
    field = KIND_PREF_FIELD.get(kind)
    if not field:
        return False
    return bool(getattr(user, field, False))


def send_templated_email(*, to_email: str, subject: str, template_base: str, context: dict) -> None:
    text_body = render_to_string(f'emails/{template_base}.txt', context)
    html_body = render_to_string(f'emails/{template_base}.html', context)
    message = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to_email],
    )
    message.attach_alternative(html_body, 'text/html')
    message.send(fail_silently=False)


def enqueue_email(task_name: str, *args, **kwargs) -> None:
    from notifications import tasks

    task = getattr(tasks, task_name)
    task.delay(*args, **kwargs)


def uid_for_user(user) -> str:
    return urlsafe_base64_encode(force_bytes(user.pk))


def send_verification_email(user) -> None:
    uid = uid_for_user(user)
    token = email_verify_token_generator.make_token(user)
    link = spa_url(f'/verify-email/?uid={uid}&token={token}')
    send_templated_email(
        to_email=user.email,
        subject='Подтвердите email — VSRALA',
        template_base='verify_email',
        context={
            'display_name': user.display_name,
            'verify_url': link,
        },
    )


def send_registration_pending_email(user) -> None:
    send_templated_email(
        to_email=user.email,
        subject='Заявка принята — ждём одобрения · VSRALA',
        template_base='registration_pending',
        context={
            'display_name': user.display_name,
            'login_url': spa_url('/login/'),
        },
    )


def send_registration_approved_email(user) -> None:
    send_templated_email(
        to_email=user.email,
        subject='Доступ одобрен — VSRALA',
        template_base='registration_approved',
        context={
            'display_name': user.display_name,
            'login_url': spa_url('/login/'),
        },
    )


def send_registration_rejected_email(user) -> None:
    send_templated_email(
        to_email=user.email,
        subject='Заявка отклонена — VSRALA',
        template_base='registration_rejected',
        context={
            'display_name': user.display_name,
        },
    )


def notify_admins_new_registration(application_id: int) -> None:
    from django.urls import reverse

    from profiles.models import RegistrationApplication

    application = (
        RegistrationApplication.objects
        .select_related('user')
        .filter(pk=application_id)
        .first()
    )
    if not application:
        return

    user = application.user
    change_path = reverse(
        'admin:profiles_registrationapplication_change',
        args=[application.pk],
    )
    admins = User.objects.filter(is_superuser=True, is_active=True).exclude(email='')
    for admin_user in admins:
        send_templated_email(
            to_email=admin_user.email,
            subject=f'Новая заявка на регистрацию: {user.email}',
            template_base='admin_new_registration',
            context={
                'admin_name': admin_user.display_name,
                'user_email': user.email,
                'user_name': user.display_name,
                'referral_source': application.get_referral_source_display(),
                'referral_detail': application.referral_detail,
                'about': application.about,
                'admin_url': admin_url(change_path),
            },
        )


def send_password_reset_email(user) -> None:
    uid = uid_for_user(user)
    token = password_reset_token_generator.make_token(user)
    link = spa_url(f'/reset-password/?uid={uid}&token={token}')
    send_templated_email(
        to_email=user.email,
        subject='Сброс пароля — VSRALA',
        template_base='password_reset',
        context={
            'display_name': user.display_name,
            'reset_url': link,
        },
    )


def notify_comment(*, recipient_id: int, actor_id: int, activity_id: int, activity_title: str) -> None:
    recipient = User.objects.filter(pk=recipient_id).first()
    actor = User.objects.filter(pk=actor_id).first()
    if not recipient or not actor or not should_notify(recipient, KIND_COMMENT):
        return
    send_templated_email(
        to_email=recipient.email,
        subject=f'{actor.display_name} прокомментировал(а) вашу тренировку',
        template_base='notify_comment',
        context={
            'display_name': recipient.display_name,
            'actor_name': actor.display_name,
            'activity_title': activity_title or 'Тренировка',
            'activity_url': spa_url(f'/activities/{activity_id}/'),
            'settings_url': spa_url('/settings/'),
        },
    )


def notify_reaction(*, recipient_id: int, actor_id: int, activity_id: int, activity_title: str, emoji: str) -> None:
    recipient = User.objects.filter(pk=recipient_id).first()
    actor = User.objects.filter(pk=actor_id).first()
    if not recipient or not actor or not should_notify(recipient, KIND_REACTION):
        return
    send_templated_email(
        to_email=recipient.email,
        subject=f'{actor.display_name} отреагировал(а) на вашу тренировку',
        template_base='notify_reaction',
        context={
            'display_name': recipient.display_name,
            'actor_name': actor.display_name,
            'emoji': emoji,
            'activity_title': activity_title or 'Тренировка',
            'activity_url': spa_url(f'/activities/{activity_id}/'),
            'settings_url': spa_url('/settings/'),
        },
    )


def notify_follow_request(*, recipient_id: int, actor_id: int) -> None:
    recipient = User.objects.filter(pk=recipient_id).first()
    actor = User.objects.filter(pk=actor_id).first()
    if not recipient or not actor or not should_notify(recipient, KIND_FOLLOW_REQUEST):
        return
    send_templated_email(
        to_email=recipient.email,
        subject=f'{actor.display_name} хочет подписаться на вас',
        template_base='notify_follow_request',
        context={
            'display_name': recipient.display_name,
            'actor_name': actor.display_name,
            'requests_url': spa_url('/people/requests/'),
            'settings_url': spa_url('/settings/'),
        },
    )


def notify_new_follower(*, recipient_id: int, actor_id: int) -> None:
    recipient = User.objects.filter(pk=recipient_id).first()
    actor = User.objects.filter(pk=actor_id).first()
    if not recipient or not actor or not should_notify(recipient, KIND_NEW_FOLLOWER):
        return
    send_templated_email(
        to_email=recipient.email,
        subject=f'{actor.display_name} подписался(ась) на вас',
        template_base='notify_new_follower',
        context={
            'display_name': recipient.display_name,
            'actor_name': actor.display_name,
            'profile_url': spa_url(f'/people/{actor.pk}/'),
            'settings_url': spa_url('/settings/'),
        },
    )


def notify_follow_accepted(*, recipient_id: int, actor_id: int) -> None:
    """Notify requester that their follow request was accepted (same pref as new follower)."""
    recipient = User.objects.filter(pk=recipient_id).first()
    actor = User.objects.filter(pk=actor_id).first()
    if not recipient or not actor or not should_notify(recipient, KIND_NEW_FOLLOWER):
        return
    send_templated_email(
        to_email=recipient.email,
        subject=f'{actor.display_name} принял(а) ваш запрос на подписку',
        template_base='notify_follow_accepted',
        context={
            'display_name': recipient.display_name,
            'actor_name': actor.display_name,
            'profile_url': spa_url(f'/people/{actor.pk}/'),
            'settings_url': spa_url('/settings/'),
        },
    )
