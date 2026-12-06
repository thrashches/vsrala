from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.utils.translation import gettext_lazy as _

from .models import FollowRequest, Profile, ProfileMetricSample, RegistrationApplication
from .photo_preview import apply_photo_preview, clear_photo_preview
from .registration import approve_application, reject_application
from .tasks import generate_photo_previews_for_profiles


class FollowsInline(admin.TabularInline):
    model = Profile.follows.through
    fk_name = 'user'


@admin.register(Profile)
class ProfileAdmin(UserAdmin):
    ordering = ['-id']
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (_('Personal info'), {
            'fields': (
                'first_name', 'last_name', 'photo', 'photo_preview',
                'telegram', 'instagram', 'vk', 'is_public',
            ),
        }),
        (_('Permissions'), {'fields': ('is_active', 'email_verified', 'is_staff', 'is_superuser',
                                       'groups', 'user_permissions')}),
        (_('Email notifications'), {
            'fields': (
                'email_notifications_enabled',
                'notify_comment',
                'notify_reaction',
                'notify_follow_request',
                'notify_new_follower',
            ),
        }),
        (_('Important dates'), {'fields': ('last_login', 'date_joined')}),
    )
    readonly_fields = ('photo_preview',)
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'password1', 'password2'),
        }),
    )
    list_display = ('email', 'first_name', 'last_name', 'is_public', 'email_verified', 'is_staff')
    search_fields = ('email', 'first_name', 'last_name')
    list_filter = ('is_public', 'is_staff', 'is_active', 'email_verified', 'email_notifications_enabled')
    inlines = [
        FollowsInline,
    ]
    actions = [
        'enqueue_photo_preview_generation',
        'enqueue_gentle_year_sync',
    ]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if 'photo' in form.changed_data:
            if obj.photo:
                apply_photo_preview(obj)
            else:
                clear_photo_preview(obj)

    @admin.action(description='Сгенерировать превью аватара (фоном)')
    def enqueue_photo_preview_generation(self, request, queryset):
        profile_ids = list(queryset.values_list('pk', flat=True))
        if not profile_ids:
            self.message_user(request, 'Не выбран ни один профиль.', messages.WARNING)
            return
        generate_photo_previews_for_profiles.delay(profile_ids)
        self.message_user(
            request,
            f'Запущена фоновая генерация превью аватара для {len(profile_ids)} профил(ей).',
            messages.SUCCESS,
        )

    @admin.action(description='Щадящая синхронизация тренировок с начала года')
    def enqueue_gentle_year_sync(self, request, queryset):
        from integrations.tasks import enqueue_gentle_year_sync_for_profiles

        profile_ids = list(queryset.values_list('pk', flat=True))
        if not profile_ids:
            self.message_user(request, 'Не выбран ни один профиль.', messages.WARNING)
            return

        result = enqueue_gentle_year_sync_for_profiles(profile_ids)
        if not result.get('enqueued'):
            self.message_user(
                request,
                'У выбранных пользователей нет активных подключений Garmin/Intervals.',
                messages.WARNING,
            )
            return

        self.message_user(
            request,
            (
                f'В очередь поставлена щадящая синхронизация с начала года: '
                f'{result["jobs"]} источников для {result["profiles"]} профил(ей). '
                f'По 3 файла за шаг, с паузами; карты/погода не генерируются сразу.'
            ),
            messages.SUCCESS,
        )


@admin.register(FollowRequest)
class FollowRequestAdmin(admin.ModelAdmin):
    list_display = ('from_user', 'to_user', 'created_at')
    search_fields = ('from_user__email', 'to_user__email')
    raw_id_fields = ('from_user', 'to_user')


@admin.register(RegistrationApplication)
class RegistrationApplicationAdmin(admin.ModelAdmin):
    list_display = (
        'user', 'status', 'referral_source', 'created_at', 'reviewed_at', 'reviewed_by',
    )
    list_filter = ('status', 'referral_source')
    search_fields = ('user__email', 'user__first_name', 'referral_detail', 'about')
    raw_id_fields = ('user', 'reviewed_by')
    readonly_fields = ('created_at', 'reviewed_at', 'reviewed_by')
    actions = ['approve_selected', 'reject_selected']
    ordering = ('-created_at',)

    fieldsets = (
        (None, {
            'fields': ('user', 'status', 'admin_note'),
        }),
        (_('Опрос'), {
            'fields': ('referral_source', 'referral_detail', 'about'),
        }),
        (_('Рассмотрение'), {
            'fields': ('reviewed_at', 'reviewed_by', 'created_at'),
        }),
    )

    def save_model(self, request, obj, form, change):
        if change and 'status' in form.changed_data:
            new_status = form.cleaned_data.get('status')
            existing = RegistrationApplication.objects.select_related('user').get(pk=obj.pk)
            if (
                new_status == RegistrationApplication.Status.APPROVED
                and existing.status != RegistrationApplication.Status.APPROVED
            ):
                existing.admin_note = form.cleaned_data.get('admin_note') or existing.admin_note
                existing.save(update_fields=['admin_note'])
                approve_application(application=existing, reviewer=request.user)
                return
            if (
                new_status == RegistrationApplication.Status.REJECTED
                and existing.status != RegistrationApplication.Status.REJECTED
            ):
                existing.admin_note = form.cleaned_data.get('admin_note') or existing.admin_note
                existing.save(update_fields=['admin_note'])
                reject_application(application=existing, reviewer=request.user)
                return
        super().save_model(request, obj, form, change)

    @admin.action(description='Одобрить выбранные заявки')
    def approve_selected(self, request, queryset):
        count = 0
        for application in queryset.select_related('user'):
            if application.status == RegistrationApplication.Status.APPROVED:
                continue
            approve_application(application=application, reviewer=request.user)
            count += 1
        self.message_user(
            request,
            f'Одобрено заявок: {count}. Пользователям отправлены письма.',
            messages.SUCCESS if count else messages.WARNING,
        )

    @admin.action(description='Отклонить выбранные заявки')
    def reject_selected(self, request, queryset):
        count = 0
        for application in queryset.select_related('user'):
            if application.status == RegistrationApplication.Status.REJECTED:
                continue
            reject_application(application=application, reviewer=request.user)
            count += 1
        self.message_user(
            request,
            f'Отклонено заявок: {count}. Пользователям отправлены письма.',
            messages.SUCCESS if count else messages.WARNING,
        )


@admin.register(ProfileMetricSample)
class ProfileMetricSampleAdmin(admin.ModelAdmin):
    list_display = ('profile', 'metric', 'recorded_on', 'value', 'source', 'updated_at')
    list_filter = ('metric', 'source')
    search_fields = ('profile__email', 'external_key')
    raw_id_fields = ('profile',)
    date_hierarchy = 'recorded_on'
