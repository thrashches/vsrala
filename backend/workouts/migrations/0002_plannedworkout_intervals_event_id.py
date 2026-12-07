from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('workouts', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='plannedworkout',
            name='intervals_event_id',
            field=models.BigIntegerField(
                blank=True,
                db_index=True,
                help_text='ID события в Intervals.icu',
                null=True,
            ),
        ),
        migrations.AddIndex(
            model_name='plannedworkout',
            index=models.Index(
                fields=['profile', 'intervals_event_id'],
                name='workouts_pl_profile_0c8f2a_idx',
            ),
        ),
        migrations.AddConstraint(
            model_name='plannedworkout',
            constraint=models.UniqueConstraint(
                condition=models.Q(('intervals_event_id__isnull', False)),
                fields=('profile', 'intervals_event_id'),
                name='uniq_planned_intervals_event_per_profile',
            ),
        ),
    ]
