from __future__ import annotations

from django.conf import settings
from django.db import models

from workouts.intervals_syntax import WorkoutSyntaxError, parse_and_estimate


class WorkoutFolder(models.Model):
    profile = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='workout_folders',
    )
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='children',
    )
    name = models.CharField(max_length=120)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'name', 'pk']
        indexes = [
            models.Index(fields=['profile', 'parent']),
        ]

    def __str__(self) -> str:
        return self.name


class Workout(models.Model):
    """Reusable workout in the user's library."""

    profile = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='workouts',
    )
    folder = models.ForeignKey(
        WorkoutFolder,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='workouts',
    )
    name = models.CharField(max_length=200)
    activity_type = models.ForeignKey(
        'activities.ActivityType',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='workouts',
    )
    description = models.TextField(blank=True, default='')
    workout_doc = models.JSONField(default=dict, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)
    planned_load = models.DecimalField(max_digits=8, decimal_places=1, null=True, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'name', 'pk']
        indexes = [
            models.Index(fields=['profile', 'folder']),
        ]

    def __str__(self) -> str:
        return self.name

    def apply_description(self, text: str, ftp=None) -> None:
        result = parse_and_estimate(text, ftp=ftp)
        self.description = text
        self.workout_doc = result['workout_doc']
        self.duration_seconds = result['duration_seconds']
        self.planned_load = result['planned_load']


class PlannedWorkout(models.Model):
    """Scheduled workout on the athlete calendar."""

    profile = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='planned_workouts',
    )
    scheduled_on = models.DateField(db_index=True)
    name = models.CharField(max_length=200)
    activity_type = models.ForeignKey(
        'activities.ActivityType',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='planned_workouts',
    )
    description = models.TextField(blank=True, default='')
    workout_doc = models.JSONField(default=dict, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)
    planned_load = models.DecimalField(max_digits=8, decimal_places=1, null=True, blank=True)
    source_workout = models.ForeignKey(
        Workout,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='planned_copies',
    )
    intervals_event_id = models.BigIntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text='ID события в Intervals.icu',
    )
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['scheduled_on', 'sort_order', 'pk']
        indexes = [
            models.Index(fields=['profile', 'scheduled_on']),
            models.Index(fields=['profile', 'intervals_event_id']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['profile', 'intervals_event_id'],
                condition=models.Q(intervals_event_id__isnull=False),
                name='uniq_planned_intervals_event_per_profile',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.scheduled_on}: {self.name}'

    def apply_description(self, text: str, ftp=None) -> None:
        result = parse_and_estimate(text, ftp=ftp)
        self.description = text
        self.workout_doc = result['workout_doc']
        self.duration_seconds = result['duration_seconds']
        self.planned_load = result['planned_load']

    def copy_from_workout(self, workout: Workout) -> None:
        self.name = workout.name
        self.activity_type = workout.activity_type
        self.description = workout.description
        self.workout_doc = workout.workout_doc
        self.duration_seconds = workout.duration_seconds
        self.planned_load = workout.planned_load
        self.source_workout = workout


# Re-export for callers that want the exception type near models.
__all__ = [
    'WorkoutFolder',
    'Workout',
    'PlannedWorkout',
    'WorkoutSyntaxError',
]
