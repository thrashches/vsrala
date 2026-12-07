from django.contrib import admin

from workouts.models import PlannedWorkout, Workout, WorkoutFolder


@admin.register(WorkoutFolder)
class WorkoutFolderAdmin(admin.ModelAdmin):
    list_display = ('name', 'profile', 'parent', 'sort_order', 'updated_at')
    list_filter = ('profile',)
    search_fields = ('name', 'profile__email')
    raw_id_fields = ('profile', 'parent')


@admin.register(Workout)
class WorkoutAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'profile', 'folder', 'activity_type',
        'duration_seconds', 'planned_load', 'updated_at',
    )
    list_filter = ('activity_type',)
    search_fields = ('name', 'profile__email')
    raw_id_fields = ('profile', 'folder', 'activity_type')
    readonly_fields = ('workout_doc', 'duration_seconds', 'planned_load', 'created_at', 'updated_at')


@admin.register(PlannedWorkout)
class PlannedWorkoutAdmin(admin.ModelAdmin):
    list_display = (
        'scheduled_on', 'name', 'profile', 'activity_type',
        'duration_seconds', 'planned_load', 'updated_at',
    )
    list_filter = ('activity_type',)
    search_fields = ('name', 'profile__email')
    date_hierarchy = 'scheduled_on'
    raw_id_fields = ('profile', 'activity_type', 'source_workout')
    readonly_fields = ('workout_doc', 'duration_seconds', 'planned_load', 'created_at', 'updated_at')
