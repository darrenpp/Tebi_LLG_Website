from pathlib import Path
import subprocess
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from content.models import Video

class Command(BaseCommand):
    help = 'Generate poster thumbnails for local MP4 videos that do not already have one.'
    def handle(self, *args, **options):
        try:
            import imageio_ffmpeg
        except ImportError as exc:
            raise CommandError('Install imageio-ffmpeg first: pip install imageio-ffmpeg') from exc
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        static_root = Path(settings.BASE_DIR) / 'static'
        count = 0
        for video in Video.objects.filter(static_video_path__gt=''):
            if video.poster_static_path:
                continue
            source = static_root / video.static_video_path
            if not source.exists():
                self.stdout.write(self.style.WARNING(f'Missing video: {source}'))
                continue
            safe = ''.join(ch if ch.isalnum() else '-' for ch in video.title.lower()).strip('-')[:80]
            poster_rel = f'core/video/thumbnails/{safe}.jpg'
            poster = static_root / poster_rel
            poster.parent.mkdir(parents=True, exist_ok=True)
            cmd = [ffmpeg, '-y', '-ss', '00:00:02', '-i', str(source), '-frames:v', '1', '-q:v', '3', str(poster)]
            result = subprocess.run(cmd, text=True, capture_output=True)
            if result.returncode == 0:
                video.poster_static_path = poster_rel
                video.save(update_fields=['poster_static_path'])
                count += 1
            else:
                self.stdout.write(self.style.WARNING(f'Could not thumbnail {source.name}; leaving without poster.'))
        self.stdout.write(self.style.SUCCESS(f'Generated {count} thumbnails.'))
