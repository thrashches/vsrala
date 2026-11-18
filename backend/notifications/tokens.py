from django.contrib.auth.tokens import PasswordResetTokenGenerator


class EmailVerifyTokenGenerator(PasswordResetTokenGenerator):
    """Token for email verification; independent of password-reset tokens."""

    def _make_hash_value(self, user, timestamp):
        email = getattr(user, 'email', '') or ''
        verified = getattr(user, 'email_verified', False)
        return f'{user.pk}{user.password}{timestamp}{email}{verified}'


email_verify_token_generator = EmailVerifyTokenGenerator()
password_reset_token_generator = PasswordResetTokenGenerator()
