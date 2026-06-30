from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('content', '0003_production_workflow_seo')]

    operations = [
        migrations.AddField(
            model_name='video',
            name='gallery_category',
            field=models.CharField(
                choices=[
                    ('sport', 'Sport'),
                    ('prayer', 'Prayer'),
                    ('youth', 'Youth'),
                    ('awareness', 'Awareness'),
                    ('cleanup', 'Community cleanup'),
                    ('peace', 'Peace awareness'),
                    ('trailer', 'Homepage trailer'),
                    ('youtube', 'YouTube'),
                ],
                default='youth',
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name='galleryitem',
            name='gallery_category',
            field=models.CharField(
                choices=[
                    ('sport', 'Sport'),
                    ('prayer', 'Prayer'),
                    ('youth', 'Youth'),
                    ('awareness', 'Awareness'),
                    ('cleanup', 'Community cleanup'),
                    ('peace', 'Peace awareness'),
                    ('trailer', 'Homepage trailer'),
                    ('youtube', 'YouTube'),
                ],
                default='youth',
                max_length=30,
            ),
        ),
    ]
