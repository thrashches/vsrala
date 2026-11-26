from datetime import datetime, timezone

from django.core import mail
from django.test import TestCase, override_settings
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from activities.comments import create_comment
from activities.models import Activity
from activities.reactions import toggle_reaction
from notifications.tokens import email_verify_token_generator, password_reset_token_generator
from profiles.models import Profile, RegistrationApplication
from profiles.registration import approve_application, reject_application
from profiles.services import accept_follow_request, toggle_follow


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class RegisterVerifyResetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = Profile.objects.create_superuser(
            email='admin@example.com', password='AdminPass123',
        )

    def test_register_creates_inactive_user_application_and_sends_email(self):
        response = self.client.post('/api/auth/register/', {
            'email': 'new@example.com',
            'password': 'StrongPass123',
            'first_name': 'Rider',
            'referral_source': 'friends',
            'about': 'Катаю шоссе',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        user = Profile.objects.get(email='new@example.com')
        self.assertFalse(user.is_active)
        self.assertFalse(user.email_verified)
        app = user.registration_application
        self.assertEqual(app.status, RegistrationApplication.Status.PENDING)
        self.assertEqual(app.referral_source, 'friends')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Подтвердите email', mail.outbox[0].subject)
        self.assertIn('бета', mail.outbox[0].body.lower())

    def test_register_requires_referral_source(self):
        response = self.client.post('/api/auth/register/', {
            'email': 'noref@example.com',
            'password': 'StrongPass123',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_login_rejected_until_verified(self):
        Profile.objects.create_user(
            email='pending@example.com',
            password='StrongPass123',
            is_active=False,
            email_verified=False,
        )
        response = self.client.post('/api/auth/token/', {
            'email': 'pending@example.com',
            'password': 'StrongPass123',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('подтвердите', str(response.data).lower())

    def test_verify_email_keeps_inactive_and_notifies(self):
        user = Profile.objects.create_user(
            email='verify@example.com',
            password='StrongPass123',
            is_active=False,
            email_verified=False,
        )
        RegistrationApplication.objects.create(
            user=user,
            referral_source=RegistrationApplication.ReferralSource.SEARCH,
        )
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = email_verify_token_generator.make_token(user)
        response = self.client.post('/api/auth/verify-email/', {
            'uid': uid,
            'token': token,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'pending_approval')
        self.assertNotIn('token', response.data)
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertTrue(user.email_verified)
        subjects = [m.subject for m in mail.outbox]
        self.assertTrue(any('одобрения' in s.lower() or 'ожида' in s.lower() for s in subjects))
        self.assertTrue(any('Новая заявка' in s for s in subjects))

    def test_login_rejected_while_awaiting_approval(self):
        Profile.objects.create_user(
            email='waiting@example.com',
            password='StrongPass123',
            is_active=False,
            email_verified=True,
        )
        response = self.client.post('/api/auth/token/', {
            'email': 'waiting@example.com',
            'password': 'StrongPass123',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('одобрения', str(response.data).lower())

    def test_approve_and_reject_application(self):
        user = Profile.objects.create_user(
            email='decide@example.com',
            password='StrongPass123',
            is_active=False,
            email_verified=True,
        )
        application = RegistrationApplication.objects.create(
            user=user,
            referral_source=RegistrationApplication.ReferralSource.CLUB,
            about='Групповые заезды',
        )
        mail.outbox.clear()
        approve_application(application=application, reviewer=self.admin)
        user.refresh_from_db()
        application.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(application.status, RegistrationApplication.Status.APPROVED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('одобрен', mail.outbox[0].subject.lower())

        other = Profile.objects.create_user(
            email='nope@example.com',
            password='StrongPass123',
            is_active=False,
            email_verified=True,
        )
        rejected_app = RegistrationApplication.objects.create(
            user=other,
            referral_source=RegistrationApplication.ReferralSource.OTHER,
            referral_detail='Форум',
        )
        mail.outbox.clear()
        reject_application(application=rejected_app, reviewer=self.admin)
        other.refresh_from_db()
        rejected_app.refresh_from_db()
        self.assertFalse(other.is_active)
        self.assertEqual(rejected_app.status, RegistrationApplication.Status.REJECTED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('отклонен', mail.outbox[0].subject.lower())

    def test_password_reset_flow(self):
        user = Profile.objects.create_user(
            email='reset@example.com', password='OldPass12345',
        )
        Token.objects.create(user=user)
        response = self.client.post('/api/auth/password-reset/', {
            'email': 'reset@example.com',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = password_reset_token_generator.make_token(user)
        response = self.client.post('/api/auth/password-reset/confirm/', {
            'uid': uid,
            'token': token,
            'new_password': 'NewPass12345',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password('NewPass12345'))
        self.assertFalse(Token.objects.filter(user=user).exists())

    def test_password_reset_unknown_email_same_response(self):
        response = self.client.post('/api/auth/password-reset/', {
            'email': 'nobody@example.com',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_me_notification_prefs(self):
        user = Profile.objects.create_user(
            email='prefs@example.com', password='secret123',
        )
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.patch('/api/me/', {
            'email_notifications_enabled': False,
            'notify_comment': False,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['email_notifications_enabled'])
        self.assertFalse(response.data['notify_comment'])
        user.refresh_from_db()
        self.assertFalse(user.email_notifications_enabled)

    def test_register_stores_email_lowercase(self):
        response = self.client.post('/api/auth/register/', {
            'email': 'User@Example.COM',
            'password': 'StrongPass123',
            'referral_source': 'friends',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        user = Profile.objects.get(email='user@example.com')
        self.assertEqual(user.email, 'user@example.com')

    def test_register_rejects_duplicate_different_case(self):
        Profile.objects.create_user(email='taken@example.com', password='StrongPass123')
        response = self.client.post('/api/auth/register/', {
            'email': 'Taken@Example.com',
            'password': 'StrongPass123',
            'referral_source': 'friends',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.data)

    def test_login_accepts_different_case(self):
        Profile.objects.create_user(
            email='LoginCase@Example.com',
            password='StrongPass123',
            is_active=True,
            email_verified=True,
        )
        response = self.client.post('/api/auth/token/', {
            'email': 'logincase@example.com',
            'password': 'StrongPass123',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('token', response.data)

    def test_password_reset_accepts_different_case(self):
        Profile.objects.create_user(
            email='ResetCase@Example.com', password='OldPass12345',
        )
        response = self.client.post('/api/auth/password-reset/', {
            'email': 'resetcase@example.com',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

    def test_me_email_change_stores_lowercase(self):
        user = Profile.objects.create_user(
            email='old@example.com', password='secret123',
        )
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.patch('/api/me/', {
            'email': 'NewEmail@Example.COM',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.email, 'newemail@example.com')
        self.assertFalse(user.email_verified)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class ProductNotificationTests(TestCase):
    def setUp(self):
        self.owner = Profile.objects.create_user(
            email='owner@example.com', password='secret123', first_name='Owner',
        )
        self.actor = Profile.objects.create_user(
            email='actor@example.com', password='secret123', first_name='Actor',
        )
        self.activity = Activity.objects.create(
            profile=self.owner,
            title='Morning ride',
            started_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
            distance=10,
        )

    def test_comment_sends_email(self):
        create_comment(self.activity, self.actor, 'Nice ride!')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('прокомментировал', mail.outbox[0].subject)

    def test_comment_respects_opt_out(self):
        self.owner.email_notifications_enabled = False
        self.owner.save(update_fields=['email_notifications_enabled'])
        create_comment(self.activity, self.actor, 'Hello')
        self.assertEqual(len(mail.outbox), 0)

    def test_new_reaction_sends_email(self):
        toggle_reaction(self.activity, self.actor, '👍')
        self.assertEqual(len(mail.outbox), 1)
        toggle_reaction(self.activity, self.actor, '👍')  # remove
        self.assertEqual(len(mail.outbox), 1)

    def test_follow_and_request_emails(self):
        private = Profile.objects.create_user(
            email='private@example.com', password='secret123', is_public=False,
        )
        toggle_follow(viewer=self.actor, target=self.owner)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('подписал', mail.outbox[0].subject.lower())

        mail.outbox.clear()
        result = toggle_follow(viewer=self.actor, target=private)
        self.assertTrue(result.request_pending)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('подписаться', mail.outbox[0].subject.lower())

        mail.outbox.clear()
        req = private.incoming_follow_requests.get()
        accept_follow_request(follow_request=req)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('принял', mail.outbox[0].subject.lower())
