from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('members', '0001_initial')]
    operations = [migrations.AddField(model_name='profile', name='role', field=models.CharField(choices=[('member','Member'),('ward_representative','Ward representative'),('moderator','Moderator'),('admin','Admin')], default='member', max_length=30))]
