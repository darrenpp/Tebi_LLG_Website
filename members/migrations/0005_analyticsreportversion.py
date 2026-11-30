from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('members', '0004_profile_account_created_country_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='AnalyticsReportVersion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(default='Tebi LLG System Admin Analytics Report', max_length=160)),
                ('filter_signature', models.CharField(db_index=True, max_length=64)),
                ('data_signature', models.CharField(db_index=True, max_length=64)),
                ('filter_querystring', models.CharField(blank=True, max_length=700)),
                ('filters', models.JSONField(blank=True, default=dict)),
                ('version_number', models.PositiveIntegerField()),
                ('ai_summary', models.TextField()),
                ('ai_recommendations', models.JSONField(blank=True, default=list)),
                ('summary_snapshot', models.JSONField(blank=True, default=dict)),
                ('generated_at', models.DateTimeField(auto_now_add=True)),
                ('generated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='generated_analytics_reports', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-generated_at'],
                'constraints': [
                    models.UniqueConstraint(fields=('filter_signature', 'data_signature'), name='unique_analytics_report_data_version'),
                ],
            },
        ),
    ]
