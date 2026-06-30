from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('content', '0001_initial')]
    operations = [
        migrations.AlterModelOptions(name='video', options={'ordering': ['sort_order', '-published_at', 'title']}),
        migrations.AlterField(model_name='video', name='youtube_url', field=models.URLField(blank=True)),
        migrations.AddField(model_name='video', name='category', field=models.CharField(choices=[('trailer', 'Homepage trailer'), ('awareness', 'Community awareness'), ('cleanup', 'Community cleanup and projects'), ('peace', 'Peace awareness'), ('youth', 'Youth development'), ('youtube', 'YouTube library')], default='awareness', max_length=30)),
        migrations.AddField(model_name='video', name='static_video_path', field=models.CharField(blank=True, help_text='Example: core/video/tebi_awareness2.mp4', max_length=260)),
        migrations.AddField(model_name='video', name='poster_static_path', field=models.CharField(blank=True, help_text='Example: core/video/tebi-llg-homepage-trailer-poster.jpg', max_length=260)),
        migrations.AddField(model_name='video', name='story_summary', field=models.TextField(blank=True)),
        migrations.AddField(model_name='video', name='duration_label', field=models.CharField(blank=True, max_length=30)),
        migrations.AddField(model_name='video', name='sort_order', field=models.PositiveIntegerField(default=0)),
        migrations.AddField(model_name='video', name='is_homepage_featured', field=models.BooleanField(default=False)),
    ]
