import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('profiles', '0013_profile_email_notifications'),
    ]

    operations = [
        migrations.CreateModel(
            name='RegistrationApplication',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('status', models.CharField(
                    choices=[
                        ('pending', 'Ожидает'),
                        ('approved', 'Одобрена'),
                        ('rejected', 'Отклонена'),
                    ],
                    db_index=True,
                    default='pending',
                    max_length=16,
                    verbose_name='статус',
                )),
                ('referral_source', models.CharField(
                    choices=[
                        ('friends', 'От друзей / знакомых'),
                        ('social', 'Соцсети / мессенджеры'),
                        ('search', 'Поиск в интернете'),
                        ('club', 'Велоклуб / сообщество'),
                        ('other', 'Другое'),
                    ],
                    max_length=32,
                    verbose_name='откуда узнали',
                )),
                ('referral_detail', models.CharField(
                    blank=True, max_length=255, verbose_name='уточнение источника',
                )),
                ('about', models.TextField(blank=True, max_length=1000, verbose_name='немного о себе')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='создана')),
                ('reviewed_at', models.DateTimeField(blank=True, null=True, verbose_name='рассмотрена')),
                ('admin_note', models.CharField(blank=True, max_length=500, verbose_name='заметка администратора')),
                ('reviewed_by', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name='reviewed_registration_applications',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='рассмотрел',
                )),
                ('user', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='registration_application',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='пользователь',
                )),
            ],
            options={
                'verbose_name': 'заявка на регистрацию',
                'verbose_name_plural': 'заявки на регистрацию',
                'ordering': ['-created_at'],
            },
        ),
    ]
