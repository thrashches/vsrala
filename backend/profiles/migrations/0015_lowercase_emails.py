from django.db import migrations
from django.db.models import Count
from django.db.models.functions import Lower


def lowercase_emails(apps, schema_editor):
    Profile = apps.get_model('profiles', 'Profile')
    duplicates = list(
        Profile.objects.annotate(email_ci=Lower('email'))
        .values('email_ci')
        .annotate(cnt=Count('id'))
        .filter(cnt__gt=1)
        .values_list('email_ci', flat=True)[:10]
    )
    if duplicates:
        examples = ', '.join(duplicates)
        raise RuntimeError(
            'Cannot lowercase profile emails: case-insensitive duplicates exist '
            f'({examples}). Resolve them manually, then re-run the migration.'
        )

    for profile in Profile.objects.all().iterator():
        email = (profile.email or '').strip().lower()
        if profile.email != email:
            profile.email = email
            profile.save(update_fields=['email'])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('profiles', '0014_registration_application'),
    ]

    operations = [
        migrations.RunPython(lowercase_emails, noop_reverse),
    ]
