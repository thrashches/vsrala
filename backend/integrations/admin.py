from django.contrib import admin, messages

from .models import GarminConnection, IntervalsConnection
from .tasks import enqueue_gentle_year_sync_for_profiles


class _GentleYearSyncMixin:
    @admin.action(description='Щадящая синхронизация с начала года (фоном)')
    def enqueue_gentle_year_sync(self, request, queryset):
        profile_ids = []
        skipped = 0
        for connection in queryset:
            if not connection.is_active or not connection.api_key:
                skipped += 1
                continue
            profile_ids.append(connection.profile_id)

        # Preserve selection order, drop duplicates.
        seen = set()
        unique_ids = []
        for pk in profile_ids:
            if pk in seen:
                continue
            seen.add(pk)
            unique_ids.append(pk)

        if not unique_ids:
            self.message_user(
                request,
                'Нет активных подключений с API-ключом среди выбранных.',
                messages.WARNING,
            )
            return

        result = enqueue_gentle_year_sync_for_profiles(unique_ids)
        if result.get('enqueued'):
            self.message_user(
                request,
                (
                    f'Запущена щадящая синхронизация с начала года: '
                    f'{result["jobs"]} источников для {result["profiles"]} профил(ей).'
                ),
                messages.SUCCESS,
            )
        if skipped:
            self.message_user(
                request,
                f'Пропущено {skipped} неактивных или без API-ключа.',
                messages.WARNING,
            )


@admin.register(IntervalsConnection)
class IntervalsConnectionAdmin(_GentleYearSyncMixin, admin.ModelAdmin):
    list_display = ('profile', 'athlete_id', 'is_active', 'initial_sync_done', 'last_synced_at')
    list_filter = ('is_active', 'initial_sync_done')
    search_fields = ('profile__email', 'athlete_id')
    readonly_fields = ('created_at', 'updated_at', 'last_synced_at')
    actions = ['enqueue_gentle_year_sync']


@admin.register(GarminConnection)
class GarminConnectionAdmin(_GentleYearSyncMixin, admin.ModelAdmin):
    list_display = (
        'profile', 'garmin_user_id', 'is_active', 'initial_sync_done', 'last_synced_at',
    )
    list_filter = ('is_active', 'initial_sync_done')
    search_fields = ('profile__email', 'garmin_user_id')
    readonly_fields = ('created_at', 'updated_at', 'last_synced_at', 'token_expires_at')
    actions = ['enqueue_gentle_year_sync']
