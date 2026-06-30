from django.db import migrations, models
import django.db.models.deletion

WARD_DATA = [
    (1, 'Tindiparu', 'tindiparu'),
    (2, 'Itapu', 'itapu'),
    (3, 'Hangapo 1', 'hangapo-1'),
    (4, 'Hangapo 2', 'hangapo-2'),
    (5, 'Andawale 1', 'andawale-1'),
    (6, 'Kela 1', 'kela-1'),
    (7, 'Kela 2', 'kela-2'),
    (8, 'Pai 2', 'pai-2-ward-08'),
    (9, 'Parinamu 1', 'parinamu-1'),
    (10, 'Parinamu 2', 'parinamu-2'),
    (11, 'Kuku 1', 'kuku-1'),
    (12, 'Kuku 2', 'kuku-2'),
    (13, 'Kuku 3', 'kuku-3'),
    (14, 'Hewate 1', 'hewate-1'),
    (15, 'Hewate 2', 'hewate-2'),
    (16, 'Kuandi 1', 'kuandi-1'),
    (17, 'Kuandi 2', 'kuandi-2'),
    (18, 'Pai 2', 'pai-2-ward-18'),
    (19, 'Andawale 2', 'andawale-2'),
]

def seed_wards(apps, schema_editor):
    Ward = apps.get_model('members', 'Ward')
    Profile = apps.get_model('members', 'Profile')
    for code, name, slug in WARD_DATA:
        Ward.objects.update_or_create(code=code, defaults={'name': name, 'slug': slug, 'is_active': True})
    for profile in Profile.objects.exclude(ward='').filter(ward_ref__isnull=True):
        cleaned = profile.ward.strip().lower()
        for code, name, slug in WARD_DATA:
            if cleaned in {name.lower(), f'{code:02d}. {name}'.lower(), f'{code}. {name}'.lower()}:
                profile.ward_ref = Ward.objects.get(code=code)
                profile.save(update_fields=['ward_ref'])
                break

class Migration(migrations.Migration):
    dependencies = [('members', '0002_profile_role')]
    operations = [
        migrations.CreateModel(name='Ward', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('code', models.PositiveIntegerField(unique=True)), ('name', models.CharField(max_length=120)), ('slug', models.SlugField(unique=True)), ('is_active', models.BooleanField(default=True))], options={'ordering': ['code']}),
        migrations.AddField(model_name='profile', name='ward_ref', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='members', to='members.ward')),
        migrations.RunPython(seed_wards, migrations.RunPython.noop),
    ]
