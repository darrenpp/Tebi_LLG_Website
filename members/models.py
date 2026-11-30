from django.conf import settings
import hashlib
import json

from django.db import models
from django.utils import timezone

class Ward(models.Model):
    code = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code:02d}. {self.name}'

class Profile(models.Model):
    class AccountLocationScope(models.TextChoices):
        TEBI_LLG = 'tebi_llg', 'Within Tebi LLG'
        PNG_OTHER = 'png_other', 'Elsewhere in Papua New Guinea'
        OVERSEAS = 'overseas', 'Outside Papua New Guinea'

    class AccountCreationSource(models.TextChoices):
        WEB = 'web', 'Website'
        ANDROID = 'android', 'Android mobile app'
        ADMIN = 'admin', 'Admin'
        IMPORT = 'import', 'Imported data'

    class Role(models.TextChoices):
        MEMBER = 'member', 'Member'
        WARD_REPRESENTATIVE = 'ward_representative', 'Ward representative'
        MODERATOR = 'moderator', 'Moderator'
        ADMIN = 'admin', 'Admin'
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=30, choices=Role.choices, default=Role.MEMBER)
    ward_ref = models.ForeignKey(Ward, null=True, blank=True, on_delete=models.SET_NULL, related_name='members')
    ward = models.CharField(max_length=120, blank=True, help_text='Legacy/free-text ward value retained for older records.')
    phone = models.CharField(max_length=60, blank=True)
    bio = models.TextField(blank=True)
    receives_updates = models.BooleanField(default=True)
    account_created_scope = models.CharField(max_length=20, choices=AccountLocationScope.choices, default=AccountLocationScope.TEBI_LLG)
    account_created_country = models.CharField(max_length=100, default='Papua New Guinea', blank=True)
    account_created_province = models.CharField(max_length=120, default='Hela Province', blank=True)
    account_created_district = models.CharField(max_length=120, default='Tari Pori District', blank=True)
    account_created_llg = models.CharField(max_length=120, default='Tebi LLG', blank=True)
    account_created_place = models.CharField(max_length=160, blank=True, help_text='Village, town, suburb, or current place where the account was created.')
    account_created_source = models.CharField(max_length=20, choices=AccountCreationSource.choices, default=AccountCreationSource.WEB)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self): return self.user.get_username()

    @property
    def ward_name(self):
        return str(self.ward_ref) if self.ward_ref else self.ward

    @property
    def can_moderate(self): return self.role in {self.Role.MODERATOR, self.Role.ADMIN} or self.user.is_staff

class CensusRecord(models.Model):
    class Gender(models.TextChoices):
        FEMALE = 'female', 'Female'
        MALE = 'male', 'Male'
        OTHER = 'other', 'Other'
        NOT_STATED = 'not_stated', 'Not stated'

    class MigrationDirection(models.TextChoices):
        RESIDENT_TEBI = 'resident_tebi', 'Resident in Tebi LLG'
        WITHIN_TEBI = 'within_tebi', 'Moved within Tebi LLG'
        INTO_TEBI = 'into_tebi', 'Moved into Tebi LLG'
        OUT_OF_TEBI = 'out_of_tebi', 'Moved out from Tebi LLG'
        AWAY_IN_PNG = 'away_png', 'Tebi person living elsewhere in PNG'
        OVERSEAS = 'overseas', 'Tebi person living overseas'
        UNKNOWN = 'unknown', 'Unknown'

    class CollectionSource(models.TextChoices):
        ANDROID = 'android', 'Android mobile app'
        ADMIN = 'admin', 'Admin entry'
        WEB = 'web', 'Website'
        IMPORT = 'import', 'Imported data'

    external_id = models.CharField(max_length=120, unique=True, null=True, blank=True, db_index=True, help_text='Stable record ID from the Android app for idempotent sync.')
    linked_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='census_records')
    collected_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='collected_census_records')
    ward_ref = models.ForeignKey(Ward, null=True, blank=True, on_delete=models.SET_NULL, related_name='census_records')
    home_ward_text = models.CharField(max_length=120, blank=True)
    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120, blank=True)
    gender = models.CharField(max_length=20, choices=Gender.choices, default=Gender.NOT_STATED)
    date_of_birth = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=60, blank=True)
    household_name = models.CharField(max_length=160, blank=True)
    migration_direction = models.CharField(max_length=30, choices=MigrationDirection.choices, default=MigrationDirection.RESIDENT_TEBI)
    origin_country = models.CharField(max_length=100, default='Papua New Guinea', blank=True)
    origin_province = models.CharField(max_length=120, default='Hela Province', blank=True)
    origin_district = models.CharField(max_length=120, default='Tari Pori District', blank=True)
    origin_llg = models.CharField(max_length=120, default='Tebi LLG', blank=True)
    origin_ward_or_place = models.CharField(max_length=160, blank=True)
    current_country = models.CharField(max_length=100, default='Papua New Guinea', blank=True)
    current_province = models.CharField(max_length=120, default='Hela Province', blank=True)
    current_district = models.CharField(max_length=120, default='Tari Pori District', blank=True)
    current_llg = models.CharField(max_length=120, default='Tebi LLG', blank=True)
    current_ward_or_place = models.CharField(max_length=160, blank=True)
    collection_source = models.CharField(max_length=20, choices=CollectionSource.choices, default=CollectionSource.ADMIN)
    device_id = models.CharField(max_length=120, blank=True)
    mobile_app_version = models.CharField(max_length=60, blank=True)
    collected_at = models.DateTimeField(null=True, blank=True)
    synced_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    raw_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['ward_ref__code', 'last_name', 'first_name']
        indexes = [
            models.Index(fields=['ward_ref', 'migration_direction']),
            models.Index(fields=['collection_source', 'updated_at']),
            models.Index(fields=['current_province', 'current_district']),
            models.Index(fields=['origin_province', 'origin_district']),
        ]

    def __str__(self):
        return self.full_name

    @property
    def full_name(self):
        return ' '.join(part for part in [self.first_name, self.last_name] if part).strip()

    @property
    def ward_name(self):
        return str(self.ward_ref) if self.ward_ref else self.home_ward_text


class AnalyticsReportVersion(models.Model):
    title = models.CharField(max_length=160, default='Tebi LLG System Admin Analytics Report')
    filter_signature = models.CharField(max_length=64, db_index=True)
    data_signature = models.CharField(max_length=64, db_index=True)
    filter_querystring = models.CharField(max_length=700, blank=True)
    filters = models.JSONField(default=dict, blank=True)
    version_number = models.PositiveIntegerField()
    ai_summary = models.TextField()
    ai_recommendations = models.JSONField(default=list, blank=True)
    summary_snapshot = models.JSONField(default=dict, blank=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='generated_analytics_reports',
    )
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-generated_at']
        constraints = [
            models.UniqueConstraint(
                fields=['filter_signature', 'data_signature'],
                name='unique_analytics_report_data_version',
            ),
        ]

    def __str__(self):
        return f'{self.title} v{self.version_number}'


class AIKnowledgeSource(models.Model):
    class Category(models.TextChoices):
        PLATFORM = 'platform', 'Platform operations'
        WARD_DATA = 'ward_data', 'Ward data'
        CENSUS_SUMMARY = 'census_summary', 'Census summary'
        MIGRATION_REPORT = 'migration_report', 'Migration report'
        POLICY = 'policy', 'Policy'
        DONATION = 'donation', 'Donation and trust account'
        ADMIN_INSTRUCTION = 'admin_instruction', 'Admin instruction'
        ANDROID_SYNC = 'android_sync', 'Android sync'
        OTHER = 'other', 'Other'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        APPROVED = 'approved', 'Approved for AI use'
        ARCHIVED = 'archived', 'Archived'

    title = models.CharField(max_length=180)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.ADMIN_INSTRUCTION)
    content = models.TextField()
    tags = models.CharField(max_length=240, blank=True)
    source_url = models.URLField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    is_active = models.BooleanField(default=True)
    priority = models.PositiveSmallIntegerField(default=50, help_text='Lower numbers are retrieved first when scores are equal.')
    content_hash = models.CharField(max_length=64, blank=True, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='created_ai_knowledge_sources')
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='approved_ai_knowledge_sources')
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['priority', 'title']
        indexes = [
            models.Index(fields=['status', 'is_active', 'category']),
            models.Index(fields=['updated_at']),
        ]

    def save(self, *args, **kwargs):
        payload = {
            'title': self.title,
            'category': self.category,
            'content': self.content,
            'tags': self.tags,
            'source_url': self.source_url,
            'status': self.status,
            'is_active': self.is_active,
        }
        self.content_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode('utf-8')).hexdigest()
        if self.status == self.Status.APPROVED and not self.approved_at:
            self.approved_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class AIAssistantFeedback(models.Model):
    class Rating(models.TextChoices):
        CORRECT = 'correct', 'Correct'
        WRONG = 'wrong', 'Wrong'
        NEEDS_IMPROVEMENT = 'needs_improvement', 'Needs improvement'
        CORRECTED = 'corrected', 'Corrected answer'

    class LearningStatus(models.TextChoices):
        PENDING_REVIEW = 'pending_review', 'Pending review'
        APPROVED = 'approved', 'Approved for learning'
        REJECTED = 'rejected', 'Rejected'
        BATCHED = 'batched', 'Added to training batch'
        TRAINED = 'trained', 'Training completed'

    question = models.TextField()
    assistant_answer = models.TextField()
    rating = models.CharField(max_length=30, choices=Rating.choices)
    corrected_answer = models.TextField(blank=True)
    filters = models.JSONField(default=dict, blank=True)
    retrieved_context = models.JSONField(default=list, blank=True)
    summary_snapshot = models.JSONField(default=dict, blank=True)
    learning_status = models.CharField(max_length=30, choices=LearningStatus.choices, default=LearningStatus.PENDING_REVIEW)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='created_ai_feedback')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='reviewed_ai_feedback')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['rating', 'learning_status']),
            models.Index(fields=['created_at']),
        ]

    @property
    def training_answer(self):
        return self.corrected_answer.strip() or self.assistant_answer

    def __str__(self):
        return f'{self.get_rating_display()} feedback #{self.pk or "new"}'


class AITrainingBatch(models.Model):
    class Status(models.TextChoices):
        READY = 'ready', 'Ready for controlled training'
        EXPORTED = 'exported', 'Exported'
        TRAINED = 'trained', 'Training completed'
        CANCELLED = 'cancelled', 'Cancelled'

    title = models.CharField(max_length=180, default='Tebi LLG AI approved learning batch')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.READY)
    data_signature = models.CharField(max_length=64, unique=True, db_index=True)
    source_feedback_count = models.PositiveIntegerField(default=0)
    source_knowledge_count = models.PositiveIntegerField(default=0)
    training_payload = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='prepared_ai_training_batches')
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='approved_ai_training_batches')
    feedback_records = models.ManyToManyField(AIAssistantFeedback, blank=True, related_name='training_batches')
    knowledge_sources = models.ManyToManyField(AIKnowledgeSource, blank=True, related_name='training_batches')
    prepared_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    exported_at = models.DateTimeField(null=True, blank=True)
    trained_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-prepared_at']

    def __str__(self):
        return f'{self.title} ({self.get_status_display()})'
