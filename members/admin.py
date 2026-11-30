from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from django.db.models import Count
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone

from .models import AIAssistantFeedback, AIKnowledgeSource, AITrainingBatch, AnalyticsReportVersion, CensusRecord, Profile, Ward


@admin.register(Ward)
class WardAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'member_count', 'census_count', 'is_active')
    list_editable = ('name', 'is_active')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)

    def member_count(self, obj):
        return obj.members.count()

    def census_count(self, obj):
        return obj.census_records.count()


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'role',
        'ward_name',
        'phone',
        'account_created_scope',
        'account_created_place_display',
        'account_created_source',
        'receives_updates',
        'created_at',
    )
    list_filter = (
        'role',
        'ward_ref',
        'account_created_scope',
        'account_created_source',
        'account_created_country',
        'account_created_province',
        'receives_updates',
    )
    search_fields = (
        'user__username',
        'user__email',
        'ward_ref__name',
        'ward',
        'phone',
        'account_created_country',
        'account_created_province',
        'account_created_district',
        'account_created_llg',
        'account_created_place',
    )
    autocomplete_fields = ('ward_ref',)
    fieldsets = (
        (None, {'fields': ('user', 'role', 'ward_ref', 'ward', 'phone', 'bio', 'receives_updates')}),
        ('Account creation location', {'fields': (
            'account_created_scope',
            'account_created_country',
            'account_created_province',
            'account_created_district',
            'account_created_llg',
            'account_created_place',
            'account_created_source',
        )}),
    )

    def account_created_place_display(self, obj):
        parts = [
            obj.account_created_place,
            obj.account_created_llg,
            obj.account_created_district,
            obj.account_created_province,
            obj.account_created_country,
        ]
        return ', '.join(part for part in parts if part)


@admin.register(CensusRecord)
class CensusRecordAdmin(admin.ModelAdmin):
    change_list_template = 'admin/members/censusrecord/change_list.html'
    list_display = (
        'full_name_display',
        'ward_display',
        'migration_direction',
        'origin_place',
        'current_place',
        'collection_source',
        'synced_at',
        'updated_at',
    )
    list_filter = (
        'ward_ref',
        'migration_direction',
        'collection_source',
        'gender',
        'current_country',
        'current_province',
        'origin_country',
        'origin_province',
    )
    search_fields = (
        'first_name',
        'last_name',
        'external_id',
        'phone',
        'household_name',
        'home_ward_text',
        'origin_ward_or_place',
        'current_ward_or_place',
        'device_id',
    )
    autocomplete_fields = ('ward_ref', 'linked_user', 'collected_by')
    readonly_fields = ('created_at', 'updated_at', 'synced_at', 'raw_payload')
    date_hierarchy = 'collected_at'
    fieldsets = (
        ('Person', {'fields': (
            'external_id',
            'linked_user',
            'first_name',
            'last_name',
            'gender',
            'date_of_birth',
            'phone',
            'household_name',
        )}),
        ('Tebi ward', {'fields': ('ward_ref', 'home_ward_text')}),
        ('Migration', {'fields': (
            'migration_direction',
            'origin_country',
            'origin_province',
            'origin_district',
            'origin_llg',
            'origin_ward_or_place',
            'current_country',
            'current_province',
            'current_district',
            'current_llg',
            'current_ward_or_place',
        )}),
        ('Collection', {'fields': (
            'collection_source',
            'collected_by',
            'device_id',
            'mobile_app_version',
            'collected_at',
            'synced_at',
            'notes',
        )}),
        ('Audit', {'fields': ('raw_payload', 'created_at', 'updated_at'), 'classes': ('collapse',)}),
    )

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('reports/', self.admin_site.admin_view(self.reports_view), name='members_censusrecord_reports'),
        ]
        return custom_urls + urls

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context['census_report_url'] = reverse('admin:members_censusrecord_reports')
        return super().changelist_view(request, extra_context=extra_context)

    def save_model(self, request, obj, form, change):
        if not obj.collected_by_id:
            obj.collected_by = request.user
        if not obj.collection_source:
            obj.collection_source = CensusRecord.CollectionSource.ADMIN
        super().save_model(request, obj, form, change)

    def full_name_display(self, obj):
        return obj.full_name

    full_name_display.short_description = 'Name'

    def ward_display(self, obj):
        return obj.ward_name

    ward_display.short_description = 'Tebi ward'

    def origin_place(self, obj):
        return self._place_summary(
            obj.origin_ward_or_place,
            obj.origin_llg,
            obj.origin_district,
            obj.origin_province,
            obj.origin_country,
        )

    def current_place(self, obj):
        return self._place_summary(
            obj.current_ward_or_place,
            obj.current_llg,
            obj.current_district,
            obj.current_province,
            obj.current_country,
        )

    def _place_summary(self, place, llg, district, province, country):
        parts = [place, llg, district, province, country]
        return ', '.join(part for part in parts if part)

    def _add_bar_metrics(self, rows, total_key='total'):
        max_total = max([row[total_key] for row in rows] or [0])
        grand_total = sum(row[total_key] for row in rows)
        for row in rows:
            row['bar_percent'] = round((row[total_key] / max_total) * 100, 1) if max_total else 0
            row['share_percent'] = round((row[total_key] / grand_total) * 100, 1) if grand_total else 0
        return rows

    def reports_view(self, request):
        records = CensusRecord.objects.select_related('ward_ref')
        profiles = Profile.objects.select_related('ward_ref', 'user')
        migration_labels = dict(CensusRecord.MigrationDirection.choices)
        scope_labels = dict(Profile.AccountLocationScope.choices)

        ward_queryset = Ward.objects.filter(is_active=True).annotate(
            census_total=Count('census_records', distinct=True),
            account_total=Count('members', distinct=True),
        ).order_by('code')
        ward_rows = [
            {
                'label': f'{ward.code:02d}. {ward.name}',
                'code': ward.code,
                'name': ward.name,
                'census_total': ward.census_total,
                'account_total': ward.account_total,
            }
            for ward in ward_queryset
        ]
        ward_census_chart_rows = self._add_bar_metrics([row.copy() for row in ward_rows], 'census_total')
        ward_account_chart_rows = self._add_bar_metrics([row.copy() for row in ward_rows], 'account_total')
        migration_rows = [
            {'label': migration_labels.get(row['migration_direction'], row['migration_direction']), 'total': row['total']}
            for row in records.values('migration_direction').annotate(total=Count('id')).order_by('-total', 'migration_direction')
        ]
        migration_rows = self._add_bar_metrics(migration_rows)
        origin_rows = [
            {
                'label': self._place_summary(row['origin_llg'], row['origin_district'], row['origin_province'], '', row['origin_country']),
                **row,
            }
            for row in records.values(
            'origin_country',
            'origin_province',
            'origin_district',
            'origin_llg',
            ).annotate(total=Count('id')).order_by('-total', 'origin_country', 'origin_province')[:25]
        ]
        origin_rows = self._add_bar_metrics(origin_rows)
        current_rows = [
            {
                'label': self._place_summary(row['current_llg'], row['current_district'], row['current_province'], '', row['current_country']),
                **row,
            }
            for row in records.values(
            'current_country',
            'current_province',
            'current_district',
            'current_llg',
            ).annotate(total=Count('id')).order_by('-total', 'current_country', 'current_province')[:25]
        ]
        current_rows = self._add_bar_metrics(current_rows)
        account_rows = [
            {
                'scope': scope_labels.get(row['account_created_scope'], row['account_created_scope']),
                'country': row['account_created_country'],
                'province': row['account_created_province'],
                'district': row['account_created_district'],
                'llg': row['account_created_llg'],
                'label': self._place_summary(
                    scope_labels.get(row['account_created_scope'], row['account_created_scope']),
                    row['account_created_llg'],
                    row['account_created_district'],
                    row['account_created_province'],
                    row['account_created_country'],
                ),
                'total': row['total'],
            }
            for row in profiles.values(
                'account_created_scope',
                'account_created_country',
                'account_created_province',
                'account_created_district',
                'account_created_llg',
            ).annotate(total=Count('id')).order_by('-total', 'account_created_scope', 'account_created_country')[:25]
        ]
        account_rows = self._add_bar_metrics(account_rows)
        latest_sync = records.exclude(synced_at__isnull=True).order_by('-synced_at').first()

        context = {
            **self.admin_site.each_context(request),
            'title': 'Census migration analytics',
            'opts': self.model._meta,
            'total_records': records.count(),
            'mobile_records': records.filter(collection_source=CensusRecord.CollectionSource.ANDROID).count(),
            'total_accounts': profiles.count(),
            'latest_sync': latest_sync.synced_at if latest_sync else None,
            'ward_rows': ward_rows,
            'ward_census_chart_rows': ward_census_chart_rows,
            'ward_account_chart_rows': ward_account_chart_rows,
            'migration_rows': migration_rows,
            'origin_rows': origin_rows,
            'current_rows': current_rows,
            'account_rows': account_rows,
            'census_changelist_url': reverse('admin:members_censusrecord_changelist'),
        }
        return TemplateResponse(request, 'admin/members/census_report.html', context)


@admin.register(AnalyticsReportVersion)
class AnalyticsReportVersionAdmin(admin.ModelAdmin):
    list_display = ('title', 'version_number', 'filter_querystring', 'generated_by', 'generated_at')
    list_filter = ('generated_at',)
    search_fields = ('title', 'ai_summary', 'filter_querystring', 'data_signature')
    readonly_fields = (
        'title',
        'filter_signature',
        'data_signature',
        'filter_querystring',
        'filters',
        'version_number',
        'ai_summary',
        'ai_recommendations',
        'summary_snapshot',
        'generated_by',
        'generated_at',
    )

    def has_add_permission(self, request):
        return False


@admin.register(AIKnowledgeSource)
class AIKnowledgeSourceAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'status', 'is_active', 'priority', 'updated_at', 'approved_by')
    list_filter = ('category', 'status', 'is_active', 'updated_at')
    search_fields = ('title', 'content', 'tags')
    readonly_fields = ('content_hash', 'created_at', 'updated_at', 'approved_at')
    list_editable = ('status', 'is_active', 'priority')
    actions = ('approve_for_ai_use', 'archive_sources')
    fieldsets = (
        (None, {'fields': ('title', 'category', 'content', 'tags', 'source_url')}),
        ('AI retrieval control', {'fields': ('status', 'is_active', 'priority', 'content_hash')}),
        ('Approval audit', {'fields': ('created_by', 'approved_by', 'approved_at', 'created_at', 'updated_at')}),
    )

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        if obj.status == AIKnowledgeSource.Status.APPROVED and not obj.approved_by_id:
            obj.approved_by = request.user
            obj.approved_at = timezone.now()
        super().save_model(request, obj, form, change)

    @admin.action(description='Approve selected knowledge for AI use')
    def approve_for_ai_use(self, request, queryset):
        queryset.update(status=AIKnowledgeSource.Status.APPROVED, is_active=True, approved_by_id=request.user.id, approved_at=timezone.now())

    @admin.action(description='Archive selected knowledge')
    def archive_sources(self, request, queryset):
        queryset.update(status=AIKnowledgeSource.Status.ARCHIVED, is_active=False)


@admin.register(AIAssistantFeedback)
class AIAssistantFeedbackAdmin(admin.ModelAdmin):
    list_display = ('short_question', 'rating', 'learning_status', 'created_by', 'created_at', 'reviewed_by')
    list_filter = ('rating', 'learning_status', 'created_at')
    search_fields = ('question', 'assistant_answer', 'corrected_answer')
    readonly_fields = ('created_at', 'updated_at', 'reviewed_at')
    actions = ('approve_for_learning', 'reject_for_learning', 'mark_training_completed')
    fieldsets = (
        (None, {'fields': ('question', 'assistant_answer', 'rating', 'corrected_answer')}),
        ('Learning control', {'fields': ('learning_status', 'filters', 'retrieved_context', 'summary_snapshot')}),
        ('Review audit', {'fields': ('created_by', 'reviewed_by', 'reviewed_at', 'created_at', 'updated_at')}),
    )

    def short_question(self, obj):
        return obj.question[:80]

    @admin.action(description='Approve selected feedback for learning')
    def approve_for_learning(self, request, queryset):
        queryset.update(learning_status=AIAssistantFeedback.LearningStatus.APPROVED, reviewed_by_id=request.user.id, reviewed_at=timezone.now())

    @admin.action(description='Reject selected feedback')
    def reject_for_learning(self, request, queryset):
        queryset.update(learning_status=AIAssistantFeedback.LearningStatus.REJECTED, reviewed_by_id=request.user.id, reviewed_at=timezone.now())

    @admin.action(description='Mark selected feedback as trained')
    def mark_training_completed(self, request, queryset):
        queryset.update(learning_status=AIAssistantFeedback.LearningStatus.TRAINED, reviewed_by_id=request.user.id, reviewed_at=timezone.now())


@admin.register(AITrainingBatch)
class AITrainingBatchAdmin(admin.ModelAdmin):
    list_display = ('title', 'status', 'source_feedback_count', 'source_knowledge_count', 'prepared_by', 'prepared_at')
    list_filter = ('status', 'prepared_at', 'trained_at')
    search_fields = ('title', 'notes', 'data_signature')
    readonly_fields = ('data_signature', 'source_feedback_count', 'source_knowledge_count', 'training_payload', 'prepared_at', 'approved_at', 'exported_at', 'trained_at')
    filter_horizontal = ('feedback_records', 'knowledge_sources')
    actions = ('mark_exported', 'mark_trained')

    @admin.action(description='Mark selected batches as exported')
    def mark_exported(self, request, queryset):
        queryset.update(status=AITrainingBatch.Status.EXPORTED, exported_at=timezone.now())

    @admin.action(description='Mark selected batches as trained')
    def mark_trained(self, request, queryset):
        queryset.update(status=AITrainingBatch.Status.TRAINED, trained_at=timezone.now())


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    extra = 0
    fk_name = 'user'


try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = (ProfileInline,)
    list_display = (
        'username',
        'email',
        'first_name',
        'last_name',
        'is_staff',
        'ward_display',
        'account_origin_display',
    )
    list_select_related = ('profile__ward_ref',)

    def ward_display(self, obj):
        profile = getattr(obj, 'profile', None)
        return profile.ward_name if profile else ''

    def account_origin_display(self, obj):
        profile = getattr(obj, 'profile', None)
        if not profile:
            return ''
        parts = [
            profile.account_created_place,
            profile.account_created_llg,
            profile.account_created_province,
            profile.account_created_country,
        ]
        return ', '.join(part for part in parts if part)
