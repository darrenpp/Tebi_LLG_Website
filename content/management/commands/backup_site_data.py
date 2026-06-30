from pathlib import Path
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

class Command(BaseCommand):
    help = 'Create a JSON backup fixture of site data.'
    def handle(self, *args, **options):
        backup_dir = Path('backups')
        backup_dir.mkdir(exist_ok=True)
        filename = backup_dir / f'tebi-llg-backup-{timezone.now().strftime("%Y%m%d-%H%M%S")}.json'
        with filename.open('w', encoding='utf-8') as handle:
            call_command('dumpdata', exclude=['contenttypes', 'auth.permission', 'sessions'], indent=2, stdout=handle)
        self.stdout.write(self.style.SUCCESS(f'Backup created: {filename}'))
