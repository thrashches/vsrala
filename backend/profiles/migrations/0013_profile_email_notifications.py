from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('profiles', '0012_profile_metric_sample'),
    ]

    operations = [
        migrations.AddField(
            model_name='profile',
            name='email_verified',
            field=models.BooleanField(default=True, verbose_name='email подтверждён'),
        ),
        migrations.AddField(
            model_name='profile',
            name='email_notifications_enabled',
            field=models.BooleanField(default=True, verbose_name='email-уведомления включены'),
        ),
        migrations.AddField(
            model_name='profile',
            name='notify_comment',
            field=models.BooleanField(default=True, verbose_name='уведомлять о комментариях'),
        ),
        migrations.AddField(
            model_name='profile',
            name='notify_reaction',
            field=models.BooleanField(default=True, verbose_name='уведомлять о реакциях'),
        ),
        migrations.AddField(
            model_name='profile',
            name='notify_follow_request',
            field=models.BooleanField(default=True, verbose_name='уведомлять о запросах на подписку'),
        ),
        migrations.AddField(
            model_name='profile',
            name='notify_new_follower',
            field=models.BooleanField(default=True, verbose_name='уведомлять о новых подписчиках'),
        ),
    ]
