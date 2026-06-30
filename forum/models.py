from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

class Category(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True, blank=True)
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    class Meta:
        ordering = ['sort_order', 'name']; verbose_name_plural = 'categories'
    def save(self, *args, **kwargs):
        if not self.slug: self.slug = slugify(self.name)
        super().save(*args, **kwargs)
    def __str__(self): return self.name

class Topic(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending moderation'
        APPROVED = 'approved', 'Approved'
        CLOSED = 'closed', 'Closed'
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='topics')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='forum_topics')
    title = models.CharField(max_length=180)
    slug = models.SlugField(blank=True)
    body = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ['-updated_at']; indexes = [models.Index(fields=['status', '-updated_at'])]
    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:45] or 'topic'
            timestamp = timezone.now().strftime('%Y%m%d%H%M%S')
            self.slug = f'{base}-{timestamp}'
        super().save(*args, **kwargs)
    def __str__(self): return self.title
    def get_absolute_url(self): return reverse('forum:topic_detail', kwargs={'pk': self.pk, 'slug': self.slug})

class Reply(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending moderation'
        APPROVED = 'approved', 'Approved'
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name='replies')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='forum_replies')
    body = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(default=timezone.now)
    class Meta:
        ordering = ['created_at']
    def __str__(self): return f'Reply by {self.author} on {self.topic}'

