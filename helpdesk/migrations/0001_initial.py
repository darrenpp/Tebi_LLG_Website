from django.db import migrations, models
class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.CreateModel(name='HelpdeskMessage', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('user_message', models.TextField()), ('assistant_reply', models.TextField(blank=True)), ('created_at', models.DateTimeField(auto_now_add=True)), ('source', models.CharField(default='fallback', max_length=40))], options={'ordering': ['-created_at']})]

