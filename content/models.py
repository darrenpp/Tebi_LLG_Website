from urllib.parse import parse_qs, urlparse
from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        abstract = True

class ApprovalStatus(models.TextChoices):
    DRAFT = 'draft', 'Draft'
    PENDING = 'pending', 'Pending review'
    APPROVED = 'approved', 'Approved'
    PUBLISHED = 'published', 'Published'
    ARCHIVED = 'archived', 'Archived'

class SEOFields(models.Model):
    seo_title = models.CharField(max_length=180, blank=True)
    seo_description = models.CharField(max_length=260, blank=True)
    seo_keywords = models.CharField(max_length=260, blank=True)
    class Meta:
        abstract = True

class GalleryCategory(models.TextChoices):
    SPORT = 'sport', 'Sport'
    PRAYER = 'prayer', 'Prayer'
    YOUTH = 'youth', 'Youth'
    AWARENESS = 'awareness', 'Awareness'
    CLEANUP = 'cleanup', 'Community cleanup'
    PEACE = 'peace', 'Peace awareness'
    TRAILER = 'trailer', 'Homepage trailer'
    YOUTUBE = 'youtube', 'YouTube'

class HeroSlide(TimeStampedModel):
    title = models.CharField(max_length=160)
    subtitle = models.TextField(blank=True)
    image = models.ImageField(upload_to='hero/', blank=True)
    static_image_path = models.CharField(max_length=220, blank=True, help_text='Example: core/img/tebi-harmonious-society.jpeg')
    cta_label = models.CharField(max_length=80, blank=True)
    cta_url = models.CharField(max_length=220, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    class Meta:
        ordering = ['sort_order', 'title']
    def __str__(self): return self.title
    @property
    def image_url(self): return self.image.url if self.image else self.static_image_path

class Program(TimeStampedModel, SEOFields):
    title = models.CharField(max_length=160)
    slug = models.SlugField(unique=True, blank=True)
    icon = models.CharField(max_length=60, blank=True)
    summary = models.TextField()
    body = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    class Meta:
        ordering = ['sort_order', 'title']
    def save(self, *args, **kwargs):
        if not self.slug: self.slug = slugify(self.title)
        super().save(*args, **kwargs)
    def __str__(self): return self.title
    def get_absolute_url(self): return reverse('content:program_detail', kwargs={'slug': self.slug})

class NewsPost(TimeStampedModel, SEOFields):
    title = models.CharField(max_length=180)
    slug = models.SlugField(unique=True, blank=True)
    excerpt = models.TextField(blank=True)
    body = models.TextField()
    image = models.ImageField(upload_to='news/', blank=True)
    static_image_path = models.CharField(max_length=220, blank=True)
    published_at = models.DateTimeField(default=timezone.now)
    is_published = models.BooleanField(default=False)
    approval_status = models.CharField(max_length=20, choices=ApprovalStatus.choices, default=ApprovalStatus.DRAFT)
    review_notes = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='approved_news_posts')
    class Meta:
        ordering = ['-published_at']
    def save(self, *args, **kwargs):
        if not self.slug: self.slug = slugify(self.title)
        if self.approval_status == ApprovalStatus.PUBLISHED: self.is_published = True
        super().save(*args, **kwargs)
    def __str__(self): return self.title
    @property
    def image_url(self): return self.image.url if self.image else self.static_image_path
    def get_absolute_url(self): return reverse('content:news_detail', kwargs={'slug': self.slug})

class Video(TimeStampedModel, SEOFields):
    class Category(models.TextChoices):
        TRAILER = 'trailer', 'Homepage trailer'
        AWARENESS = 'awareness', 'Community awareness'
        CLEANUP = 'cleanup', 'Community cleanup and projects'
        PEACE = 'peace', 'Peace awareness'
        YOUTH = 'youth', 'Youth development'
        YOUTUBE = 'youtube', 'YouTube library'
    title = models.CharField(max_length=180)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.AWARENESS)
    gallery_category = models.CharField(max_length=30, choices=GalleryCategory.choices, default=GalleryCategory.YOUTH)
    youtube_url = models.URLField(blank=True)
    static_video_path = models.CharField(max_length=260, blank=True, help_text='Example: core/video/tebi_awareness2.mp4')
    poster_static_path = models.CharField(max_length=260, blank=True, help_text='Example: core/video/tebi-llg-homepage-trailer-poster.jpg')
    description = models.TextField(blank=True)
    story_summary = models.TextField(blank=True)
    duration_label = models.CharField(max_length=30, blank=True)
    published_at = models.DateField(default=timezone.now)
    sort_order = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_homepage_featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    approval_status = models.CharField(max_length=20, choices=ApprovalStatus.choices, default=ApprovalStatus.PUBLISHED)
    review_notes = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='approved_videos')
    class Meta:
        ordering = ['sort_order', '-published_at', 'title']
    def __str__(self): return self.title
    @property
    def is_youtube(self): return bool(self.youtube_url)
    @property
    def is_local_video(self): return bool(self.static_video_path)
    @property
    def youtube_id(self):
        if not self.youtube_url: return ''
        parsed = urlparse(self.youtube_url)
        if parsed.hostname in {'youtu.be', 'www.youtu.be'}: return parsed.path.strip('/')
        if parsed.hostname and 'youtube' in parsed.hostname:
            query_id = parse_qs(parsed.query).get('v', [''])[0]
            if query_id: return query_id
            if '/embed/' in parsed.path: return parsed.path.rsplit('/embed/', 1)[-1]
        return ''
    @property
    def embed_url(self):
        video_id = self.youtube_id
        return f'https://www.youtube.com/embed/{video_id}' if video_id else self.youtube_url
    @property
    def gallery_filter_tag(self):
        return self.gallery_category or self.category

class Document(TimeStampedModel):
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    file = models.FileField(upload_to='documents/', blank=True)
    static_file_path = models.CharField(max_length=220, blank=True, help_text='Example: core/docs/notice-of-intention-association.pdf')
    sort_order = models.PositiveIntegerField(default=0)
    is_public = models.BooleanField(default=True)
    class Meta:
        ordering = ['sort_order', 'title']
    def __str__(self): return self.title
    @property
    def file_url(self): return self.file.url if self.file else self.static_file_path

class DonationAccount(TimeStampedModel):
    title = models.CharField(max_length=160, default='Foundation trust account')
    account_name = models.CharField(max_length=180, blank=True)
    bank_name = models.CharField(max_length=160, blank=True)
    branch_name = models.CharField(max_length=160, blank=True)
    account_number = models.CharField(max_length=80, blank=True)
    branch_or_bsb_code = models.CharField(max_length=80, blank=True, verbose_name='Branch / BSB code')
    swift_code = models.CharField(max_length=80, blank=True, verbose_name='SWIFT code')
    payment_reference_hint = models.CharField(max_length=180, blank=True, default='Use your full name and ward as the payment reference.')
    instructions = models.TextField(blank=True)
    confirmation_document = models.FileField(upload_to='donations/trust_accounts/', blank=True, help_text='Optional bank letter, trust account confirmation, or donation instruction document.')
    sort_order = models.PositiveIntegerField(default=0)
    show_on_homepage = models.BooleanField(default=True)
    is_active = models.BooleanField(default=False)
    class Meta:
        ordering = ['sort_order', 'title']
    def __str__(self): return self.title
    @property
    def has_bank_details(self):
        return bool(self.account_name and self.bank_name and self.account_number)

class Event(TimeStampedModel):
    title = models.CharField(max_length=180)
    start_date = models.DateField()
    location = models.CharField(max_length=180, blank=True)
    description = models.TextField(blank=True)
    is_public = models.BooleanField(default=True)
    class Meta:
        ordering = ['start_date', 'title']
    def __str__(self): return self.title

class GalleryItem(TimeStampedModel):
    title = models.CharField(max_length=160)
    image = models.ImageField(upload_to='gallery/', blank=True)
    static_image_path = models.CharField(max_length=220, blank=True)
    caption = models.TextField(blank=True)
    gallery_category = models.CharField(max_length=30, choices=GalleryCategory.choices, default=GalleryCategory.YOUTH)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    class Meta:
        ordering = ['sort_order', 'title']
    def __str__(self): return self.title
    @property
    def image_url(self): return self.image.url if self.image else self.static_image_path

class FAQ(TimeStampedModel):
    question = models.CharField(max_length=220)
    answer = models.TextField()
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    class Meta:
        ordering = ['sort_order', 'question']
    def __str__(self): return self.question
