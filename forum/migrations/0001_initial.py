from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone
class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='Category', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('name', models.CharField(max_length=120)), ('slug', models.SlugField(blank=True, unique=True)), ('description', models.TextField(blank=True)), ('sort_order', models.PositiveIntegerField(default=0)), ('is_active', models.BooleanField(default=True))], options={'verbose_name_plural': 'categories', 'ordering': ['sort_order', 'name']}),
        migrations.CreateModel(name='Topic', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('title', models.CharField(max_length=180)), ('slug', models.SlugField(blank=True)), ('body', models.TextField()), ('status', models.CharField(choices=[('pending', 'Pending moderation'), ('approved', 'Approved'), ('closed', 'Closed')], default='pending', max_length=20)), ('created_at', models.DateTimeField(default=django.utils.timezone.now)), ('updated_at', models.DateTimeField(auto_now=True)), ('author', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='forum_topics', to=settings.AUTH_USER_MODEL)), ('category', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='topics', to='forum.category'))], options={'ordering': ['-updated_at'], 'indexes': [models.Index(fields=['status', '-updated_at'], name='forum_topic_status_updated_idx')]}),
        migrations.CreateModel(name='Reply', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('body', models.TextField()), ('status', models.CharField(choices=[('pending', 'Pending moderation'), ('approved', 'Approved')], default='pending', max_length=20)), ('created_at', models.DateTimeField(default=django.utils.timezone.now)), ('author', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='forum_replies', to=settings.AUTH_USER_MODEL)), ('topic', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='replies', to='forum.topic'))], options={'ordering': ['created_at']}),
    ]

