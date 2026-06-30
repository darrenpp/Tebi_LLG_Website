from django.shortcuts import get_object_or_404, render
from .models import ApprovalStatus, Document, GalleryCategory, GalleryItem, NewsPost, Program, Video

DEFAULT_PROGRAMS = [
    {'title': 'Peace and Unity', 'summary': 'Building trust and reconciliation across all wards.', 'body': 'Tebi LLG promotes dialogue, respect, and cooperation so communities can move from conflict to shared progress.'},
    {'title': 'Law and Order', 'summary': 'Promoting justice, safety, and responsible citizenship.', 'body': 'The site highlights lawful community action, safe youth leadership, and respect for families, elders, and public institutions.'},
    {'title': 'Development and Opportunity', 'summary': 'Creating brighter futures for young people.', 'body': 'Youth programs focus on leadership, education, community service, and practical pathways to opportunity.'},
    {'title': 'Tourism and Heritage', 'summary': 'Protecting mountains, rivers, culture, and identity.', 'body': 'Tebi LLG celebrates local heritage while encouraging stewardship of land, water, and future generations.'},
]

def published_videos(): return Video.objects.filter(is_active=True, approval_status=ApprovalStatus.PUBLISHED).order_by('sort_order', '-published_at')
def program_list(request): return render(request, 'content/program_list.html', {'programs': Program.objects.filter(is_active=True).order_by('sort_order'), 'default_programs': DEFAULT_PROGRAMS})
def program_detail(request, slug): return render(request, 'content/program_detail.html', {'program': get_object_or_404(Program, slug=slug, is_active=True)})
def youth_development(request): return render(request, 'content/youth_development.html', {'programs': Program.objects.filter(is_active=True).order_by('sort_order')})
def news_list(request): return render(request, 'content/news_list.html', {'posts': NewsPost.objects.filter(is_published=True, approval_status=ApprovalStatus.PUBLISHED).order_by('-published_at')})
def news_detail(request, slug): return render(request, 'content/news_detail.html', {'post': get_object_or_404(NewsPost, slug=slug, is_published=True, approval_status=ApprovalStatus.PUBLISHED)})
def video_list(request):
    videos = published_videos()
    return render(request, 'content/video_list.html', {'homepage_video': videos.filter(is_homepage_featured=True).first(), 'awareness_videos': videos.filter(category=Video.Category.AWARENESS), 'cleanup_videos': videos.filter(category=Video.Category.CLEANUP), 'peace_videos': videos.filter(category=Video.Category.PEACE), 'youth_videos': videos.filter(category=Video.Category.YOUTH), 'youtube_videos': videos.filter(youtube_url__gt=''), 'videos': videos})
def document_list(request): return render(request, 'content/document_list.html', {'documents': Document.objects.filter(is_public=True).order_by('sort_order')})
def gallery(request):
    items = GalleryItem.objects.filter(is_active=True).order_by('sort_order')
    videos = published_videos()
    used_tags = {item.gallery_category for item in items}
    used_tags.update(video.gallery_filter_tag for video in videos)
    gallery_filters = [
        {'value': 'all', 'label': 'All media'},
        {'value': 'photo', 'label': 'Photos'},
        {'value': 'video', 'label': 'Videos'},
    ]
    gallery_filters.extend(
        {'value': choice.value, 'label': choice.label}
        for choice in GalleryCategory
        if choice.value in used_tags
    )
    return render(request, 'content/gallery.html', {
        'gallery_items': items,
        'gallery_videos': videos,
        'gallery_filters': gallery_filters,
    })
