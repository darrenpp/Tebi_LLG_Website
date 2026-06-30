from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from content.models import ApprovalStatus, Document, Event, FAQ, GalleryItem, HeroSlide, NewsPost, Program, Video
from forum.models import Category


class Command(BaseCommand):
    help = 'Seed initial Tebi LLG public content.'

    def handle(self, *args, **options):
        slides = [
            ('Harmonious Society in Tebi', '19 council wards, one people, one future. From conflict to cooperation, together we build peace.', 'core/img/tebi-harmonious-society.jpeg', 1),
            ('Youths of Tebi, the Future of PNG', 'Youth will spearhead peace in Tebi LLG through leadership, service, education, and opportunity.', 'core/img/tebi-youth-future.jpeg', 2),
            ('Empower Youth, Build Community, Inspire Future', 'Tebi LLG and the Foundation working together for unity, heritage, and development.', 'core/img/tebi-foundation-flag.jpeg', 3),
        ]
        for title, subtitle, image, order in slides:
            HeroSlide.objects.update_or_create(title=title, defaults={'subtitle': subtitle, 'static_image_path': image, 'sort_order': order, 'cta_label': 'Learn more', 'cta_url': '/about/', 'is_active': True})

        programs = [
            ('Peace and Unity', 'Dove', 'Building trust and reconciliation across all wards.'),
            ('Law and Order', 'Handshake', 'Promoting justice, respect, and safe communities.'),
            ('Development and Opportunity', 'People', 'Empowering youth and creating brighter futures.'),
            ('Tourism and Heritage', 'Leaf', 'Protecting rivers, mountains, culture, and identity for future generations.'),
        ]
        for index, (title, icon, summary) in enumerate(programs, 1):
            Program.objects.update_or_create(title=title, defaults={'icon': icon, 'summary': summary, 'body': summary, 'sort_order': index, 'featured': True, 'is_active': True})

        docs = [
            ('Tebi Community Youth Development Foundation Inc Constitution', 'The governing constitution adopted on 5 May 2026 for the Foundation.', 'core/docs/constitution-tebi-community-youth-development-foundation.pdf', 0),
            ('Notice of Intention to Apply for the Incorporation of an Association', 'Public notice document for association incorporation.', 'core/docs/notice-of-intention-association.pdf', 1),
            ('Registered Notice of Intention to Apply for Incorporation', 'Public association notice document.', 'core/docs/registered-notice-association.pdf', 2),
        ]
        for title, description, path, order in docs:
            Document.objects.update_or_create(title=title, defaults={'description': description, 'static_file_path': path, 'sort_order': order, 'is_public': True})

        news_posts = [
            ('Foundation digital platform launched', 'The Foundation website is now live with public documents, gallery media, videos, forum access, and AI helpdesk support.', 'This update marks the launch of the Tebi Community Youth Development Foundation Inc public website. Visitors can read official documents, view youth and community media, follow updates, join moderated discussions, and contact the Foundation through a structured online channel.', 3),
            ('Youth sport gallery added', 'New photos and videos from youth sport and community field activity are now available in the Gallery.', 'The gallery now records youth teamwork, sport participation, prayer, mentoring, and community presence from Tebi LLG field activity. These records help show how youth leadership and positive participation are growing through practical community action.', 2),
            ('Public constitution summary published', 'The About page now includes a structured summary of the Foundation constitution and governance rules.', 'The website now gives visitors a clearer public record of the Foundation purpose, membership rules, management committee, finance controls, records, and adoption details. This supports transparency and public confidence.', 1),
        ]
        for title, excerpt, body, days_ago in news_posts:
            NewsPost.objects.update_or_create(
                title=title,
                defaults={
                    'excerpt': excerpt,
                    'body': body,
                    'published_at': timezone.now() - timedelta(days=days_ago),
                    'is_published': True,
                    'approval_status': ApprovalStatus.PUBLISHED,
                    'seo_description': excerpt[:260],
                    'seo_keywords': 'Tebi LLG, youth development, community update',
                },
            )

        today = timezone.localdate()
        events = [
            ('Youth leadership and sport coordination', today + timedelta(days=14), 'Tebi LLG community field', 'Youth leaders, players, and mentors coordinate sport activity, conduct, and community participation.'),
            ('Community cleanup and awareness day', today + timedelta(days=28), 'Tebi LLG wards', 'Youth and community volunteers support cleanup action, awareness, and practical service.'),
            ('Foundation governance and membership briefing', today + timedelta(days=42), 'Hagapo Council Ward', 'Public briefing on membership, constitution rules, records, and Foundation participation.'),
        ]
        for title, start_date, location, description in events:
            Event.objects.update_or_create(title=title, defaults={'start_date': start_date, 'location': location, 'description': description, 'is_public': True})

        faqs = [
            ('What is Tebi LLG focused on?', 'Tebi LLG is focused on peace, unity, law and order, youth empowerment, development, tourism, and cultural heritage across 19 council wards.'),
            ('Who can join the forum?', 'Registered members can create topics and replies. Public visitors can read approved community discussions.'),
            ('How are videos added?', 'Staff can add YouTube links or local MP4 paths in the Django admin and the website displays them responsively.'),
        ]
        for index, (question, answer) in enumerate(faqs, 1):
            FAQ.objects.update_or_create(question=question, defaults={'answer': answer, 'sort_order': index, 'is_active': True})

        categories = [
            ('Peace and Unity', 'Community peace building, reconciliation, and unity discussions.'),
            ('Youth Development', 'Youth leadership, education, sports, culture, and opportunity.'),
            ('Law and Order', 'Respectful discussion about safety, responsibility, and lawful community action.'),
            ('Tourism and Heritage', 'Culture, rivers, mountains, environment, and local heritage.'),
        ]
        for index, (name, description) in enumerate(categories, 1):
            Category.objects.update_or_create(name=name, defaults={'description': description, 'sort_order': index, 'is_active': True})

        videos = [
            ('Tebi LLG: Our Land, Our Peace, Our Future', Video.Category.TRAILER, Video.Category.TRAILER, 'core/video/tebi-llg-homepage-trailer.mp4', 'core/video/tebi-llg-homepage-trailer-poster.jpg', '1:00', 'A cinematic homepage trailer telling the story of awareness, cleanup action, peace, and youth leadership across Tebi LLG.', 'The launch trailer brings the available community footage together into one clear public story: identity, awareness, practical action, peace, and a shared future.', 0, True, True),
            ('Community Awareness Gathering 1', Video.Category.AWARENESS, Video.Category.AWARENESS, 'core/video/tebi_awareness/WhatsApp Video 2026-06-25 at 12.26.25 PM.mp4', '', '0:30', 'Community awareness footage showing people gathering and listening together.', 'This clip supports the story of ward-level awareness, collective listening, and community mobilization.', 10, False, False),
            ('Community Awareness Gathering 2', Video.Category.AWARENESS, Video.Category.AWARENESS, 'core/video/tebi_awareness/WhatsApp Video 2026-06-25 at 12.26.26 PM.mp4', '', '0:30', 'A second short awareness clip for public communication and engagement.', 'This clip reinforces the public awareness theme and shows momentum across community spaces.', 11, False, False),
            ('Community Awareness Gathering 3', Video.Category.AWARENESS, Video.Category.AWARENESS, 'core/video/tebi_awareness/WhatsApp Video 2026-06-25 at 12.26.49 PM.mp4', '', '0:30', 'Community awareness footage for peace, unity, and local participation.', 'This clip helps tell the story of people coming together around shared responsibility and future planning.', 12, False, False),
            ('Community Awareness and Participation', Video.Category.AWARENESS, Video.Category.AWARENESS, 'core/video/tebi_awareness/WhatsApp Video 2026-06-25 at 12.26.51 PM.mp4', '', '1:25', 'Longer awareness footage showing local participation and community presence.', 'This clip gives the media centre deeper evidence of grassroots participation and collective awareness work.', 13, False, False),
            ('Tebi Awareness Campaign', Video.Category.AWARENESS, Video.Category.AWARENESS, 'core/video/tebi_awareness2.mp4', '', '1:02', 'Awareness campaign footage for Tebi LLG peace and community development.', 'This campaign video sits at the heart of the awareness story: people are informed, encouraged, and called into shared action.', 14, True, False),
            ('Community Cleanup Project 1', Video.Category.CLEANUP, Video.Category.CLEANUP, 'core/video/tebi_community_cleanup1.mp4', '', '1:37', 'Community cleanup project footage showing practical work and service.', 'This cleanup clip turns the story from words into action, showing people caring for their shared places.', 20, True, False),
            ('Community Cleanup Project 2', Video.Category.CLEANUP, Video.Category.CLEANUP, 'core/video/tebi_community_cleanup2.mp4', '', '0:48', 'Cleanup project footage highlighting teamwork and visible community action.', 'This clip shows practical local leadership through cleanup, service, and shared responsibility.', 21, False, False),
            ('Community Cleanup Project 3', Video.Category.CLEANUP, Video.Category.CLEANUP, 'core/video/tebi_community_cleanup3.mp4', '', '3:19', 'Extended cleanup project footage for community development storytelling.', 'This longer clip provides a fuller record of project work and collective contribution.', 22, False, False),
            ('Peace Awareness Message', Video.Category.PEACE, Video.Category.PEACE, 'core/video/tebi_peace_awareness1.mp4', '', '0:14', 'Short peace awareness message for unity and cooperation.', 'This short peace message closes the story with the core value of Tebi LLG: peace for all.', 30, True, False),
        ]
        for title, category, gallery_category, path, poster, duration, description, story, order, featured, homepage in videos:
            Video.objects.update_or_create(
                title=title,
                defaults={'category': category, 'gallery_category': gallery_category, 'static_video_path': path, 'poster_static_path': poster, 'duration_label': duration, 'description': description, 'story_summary': story, 'sort_order': order, 'is_featured': featured, 'is_homepage_featured': homepage, 'is_active': True},
            )

        gallery_items = [
            ('Tebi youth rugby lineup', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.01 PM.jpeg', 'Team lineup before a rugby match, showing discipline, identity, and unity.', 'sport', 10),
            ('Tebi youth team and supporters', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.02 PM (1).jpeg', 'Group photo with players and supporters at the field.', 'sport', 20),
            ('Training group after field session', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.02 PM (2).jpeg', 'Young men gathered after training and preparation.', 'sport', 30),
            ('Rugby match preparation', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.02 PM.jpeg', 'Players preparing for play and representing Tebi youth through sport.', 'sport', 40),
            ('Youth leadership group photo', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.03 PM (1).jpeg', 'Team and youth leaders gathered for a community sport moment.', 'youth', 50),
            ('Team huddle and instruction', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.03 PM (2).jpeg', 'Players in a huddle receiving direction and encouragement.', 'sport', 60),
            ('Prayer and unity circle', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.03 PM.jpeg', 'Youth gathered in prayer, unity, and respect before activity.', 'prayer', 70),
            ('Children and mentors at the field', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.04 PM (1).jpeg', 'Children and mentors together at a community field.', 'youth', 80),
            ('Large community sport gathering', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.04 PM (2).jpeg', 'Large group of youth, players, and community supporters.', 'sport', 90),
            ('Community team celebration', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.04 PM.jpeg', 'Community group celebrating sport, friendship, and local identity.', 'youth', 100),
            ('Tebi youth field gathering', 'core/video/tebimedia/tebillgpictures/WhatsApp Image 2026-06-27 at 12.13.05 PM.jpeg', 'Youth gathered at the field with mountains and community setting behind them.', 'youth', 110),
        ]
        for title, path, caption, category, order in gallery_items:
            GalleryItem.objects.update_or_create(
                title=title,
                defaults={'static_image_path': path, 'gallery_category': category, 'caption': caption, 'sort_order': order, 'is_active': True},
            )

        gallery_videos = [
            ('Tebi Youth Rugby Field Video 1', 'core/video/tebimedia/tebillgpictures/WhatsApp Video 2026-06-27 at 12.13.05 PM.mp4', 'Youth sport footage from the Tebi community field.', 'This gallery video records youth participation through sport, teamwork, and community presence.', 120),
            ('Tebi Youth Rugby Field Video 2', 'core/video/tebimedia/tebillgpictures/WhatsApp Video 2026-06-27 at 12.13.05 PM (1).mp4', 'Additional field footage from the Tebi youth rugby gathering.', 'This second gallery video expands the public record of youth activity and local support around sport.', 121),
        ]
        for title, path, description, story, order in gallery_videos:
            Video.objects.update_or_create(
                title=title,
                defaults={'category': Video.Category.YOUTH, 'gallery_category': Video.Category.YOUTH, 'static_video_path': path, 'poster_static_path': '', 'duration_label': '', 'description': description, 'story_summary': story, 'sort_order': order, 'is_featured': True, 'is_homepage_featured': False, 'is_active': True},
            )

        self.stdout.write(self.style.SUCCESS('Tebi LLG starter content is ready.'))
