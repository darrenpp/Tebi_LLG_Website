from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('content', '0002_video_local_media_fields'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AddField('program', 'seo_title', models.CharField(blank=True, max_length=180)),
        migrations.AddField('program', 'seo_description', models.CharField(blank=True, max_length=260)),
        migrations.AddField('program', 'seo_keywords', models.CharField(blank=True, max_length=260)),
        migrations.AddField('newspost', 'seo_title', models.CharField(blank=True, max_length=180)),
        migrations.AddField('newspost', 'seo_description', models.CharField(blank=True, max_length=260)),
        migrations.AddField('newspost', 'seo_keywords', models.CharField(blank=True, max_length=260)),
        migrations.AddField('newspost', 'approval_status', models.CharField(choices=[('draft','Draft'),('pending','Pending review'),('approved','Approved'),('published','Published'),('archived','Archived')], default='draft', max_length=20)),
        migrations.AddField('newspost', 'review_notes', models.TextField(blank=True)),
        migrations.AddField('newspost', 'approved_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('newspost', 'approved_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='approved_news_posts', to=settings.AUTH_USER_MODEL)),
        migrations.AddField('video', 'seo_title', models.CharField(blank=True, max_length=180)),
        migrations.AddField('video', 'seo_description', models.CharField(blank=True, max_length=260)),
        migrations.AddField('video', 'seo_keywords', models.CharField(blank=True, max_length=260)),
        migrations.AddField('video', 'approval_status', models.CharField(choices=[('draft','Draft'),('pending','Pending review'),('approved','Approved'),('published','Published'),('archived','Archived')], default='published', max_length=20)),
        migrations.AddField('video', 'review_notes', models.TextField(blank=True)),
        migrations.AddField('video', 'approved_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('video', 'approved_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='approved_videos', to=settings.AUTH_USER_MODEL)),
    ]
