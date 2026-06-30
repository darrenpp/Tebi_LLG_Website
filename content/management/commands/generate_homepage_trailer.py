from pathlib import Path
import subprocess
import tempfile

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Generate the Tebi LLG 60-second homepage trailer from local MP4 source clips.'

    def handle(self, *args, **options):
        try:
            import imageio_ffmpeg
        except ImportError as exc:
            raise CommandError('Install imageio-ffmpeg first: pip install imageio-ffmpeg') from exc

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        static_video = Path(settings.BASE_DIR) / 'static' / 'core' / 'video'
        output = static_video / 'tebi-llg-homepage-trailer.mp4'
        poster = static_video / 'tebi-llg-homepage-trailer-poster.jpg'
        fallback_image = Path(settings.BASE_DIR) / 'static' / 'core' / 'img' / 'tebi-harmonious-society.jpeg'
        font = Path('C:/Windows/Fonts/arialbd.ttf')
        font_arg = str(font).replace('\\', '/').replace(':', '\\:') if font.exists() else ''

        clips = [
            ('tebi_peace_awareness1.mp4', '19 WARDS. ONE TEBI LLG.', 'Our land, our peace, our future.'),
            ('tebi_awareness/WhatsApp Video 2026-06-25 at 12.26.25 PM.mp4', 'COMMUNITY AWARENESS', 'Gathering, listening, and moving together.'),
            ('tebi_awareness/WhatsApp Video 2026-06-25 at 12.26.49 PM.mp4', 'PEOPLE WITH PURPOSE', 'Every ward has a voice in the future.'),
            ('tebi_awareness2.mp4', 'FROM AWARENESS TO ACTION', 'Peace begins when communities stand together.'),
            ('tebi_community_cleanup1.mp4', 'COMMUNITY PROJECTS', 'Cleaning, serving, and caring for shared places.'),
            ('tebi_community_cleanup2.mp4', 'VISIBLE CHANGE', 'Small actions become public confidence.'),
            ('tebi_community_cleanup3.mp4', 'BUILD COMMUNITY', 'Development grows when people take ownership.'),
            ('tebi_awareness/WhatsApp Video 2026-06-25 at 12.26.51 PM.mp4', 'YOUTH AND LEADERSHIP', 'Empower youth. Build community. Inspire future.'),
            ('tebi_awareness/WhatsApp Video 2026-06-25 at 12.26.26 PM.mp4', 'PEACE FOR ALL', 'Together we build one Tebi LLG.'),
        ]

        def text_filters(title, caption):
            if not font_arg:
                return ''
            safe_title = title.replace("'", "\\'").replace(':', '\\:')
            safe_caption = caption.replace("'", "\\'").replace(':', '\\:')
            return (
                f",drawtext=fontfile='{font_arg}':text='{safe_title}':x=54:y=470:fontsize=44:fontcolor=white:shadowcolor=black:shadowx=3:shadowy=3"
                f",drawtext=fontfile='{font_arg}':text='{safe_caption}':x=56:y=532:fontsize=26:fontcolor=FFD66B:shadowcolor=black:shadowx=2:shadowy=2"
            )

        base_vf = "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1,format=yuv420p,eq=contrast=1.06:saturation=1.12,drawbox=x=0:y=430:w=1280:h=220:color=black@0.42:t=fill"
        still_vf = "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1,format=yuv420p,zoompan=z='min(zoom+0.0015,1.08)':d=201:s=1280x720:fps=30,drawbox=x=0:y=430:w=1280:h=220:color=black@0.42:t=fill"

        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            segment_paths = []
            for index, (relative, title, caption) in enumerate(clips, 1):
                source = static_video / relative
                if not source.exists():
                    raise CommandError(f'Missing source video: {source}')
                segment = temp / f'segment-{index:02d}.mp4'
                vf = base_vf + text_filters(title, caption)
                cmd = [ffmpeg, '-y', '-i', str(source), '-t', '6.7', '-vf', vf, '-an', '-r', '30', '-c:v', 'libx264', '-preset', 'medium', '-crf', '23', '-movflags', '+faststart', str(segment)]
                result = subprocess.run(cmd, text=True, capture_output=True)
                if result.returncode != 0:
                    self.stdout.write(self.style.WARNING(f'Using fallback title segment for {source.name}; source has unsupported phone-video metadata.'))
                    fallback_vf = still_vf + text_filters(title, caption)
                    fallback_cmd = [ffmpeg, '-y', '-loop', '1', '-i', str(fallback_image), '-t', '6.7', '-vf', fallback_vf, '-an', '-r', '30', '-c:v', 'libx264', '-preset', 'medium', '-crf', '23', '-movflags', '+faststart', str(segment)]
                    subprocess.run(fallback_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                segment_paths.append(segment)

            list_file = temp / 'concat.txt'
            list_file.write_text(''.join(f"file '{p.as_posix()}'\n" for p in segment_paths), encoding='utf-8')
            concat_cmd = [ffmpeg, '-y', '-f', 'concat', '-safe', '0', '-i', str(list_file), '-c', 'copy', str(output)]
            subprocess.run(concat_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            poster_cmd = [ffmpeg, '-y', '-ss', '00:00:03', '-i', str(output), '-frames:v', '1', '-q:v', '2', str(poster)]
            subprocess.run(poster_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        self.stdout.write(self.style.SUCCESS(f'Generated {output}'))
        self.stdout.write(self.style.SUCCESS(f'Generated {poster}'))
