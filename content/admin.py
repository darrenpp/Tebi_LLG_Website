from django.contrib import admin
from django.utils import timezone
from .models import ApprovalStatus, Document, DonationAccount, Event, FAQ, GalleryItem, HeroSlide, NewsPost, Program, Video

@admin.register(HeroSlide)
class HeroSlideAdmin(admin.ModelAdmin):
    list_display = ('title', 'sort_order', 'is_active'); list_editable = ('sort_order', 'is_active')
@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ('title', 'featured', 'is_active', 'sort_order'); list_editable = ('featured', 'is_active', 'sort_order'); prepopulated_fields = {'slug': ('title',)}
    fieldsets = (('Content', {'fields': ('title','slug','icon','summary','body','sort_order','featured','is_active')}), ('SEO', {'fields': ('seo_title','seo_description','seo_keywords')}))
@admin.register(NewsPost)
class NewsPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'approval_status', 'published_at', 'is_published')
    list_filter = ('approval_status', 'is_published', 'published_at')
    prepopulated_fields = {'slug': ('title',)}
    search_fields = ('title', 'excerpt', 'body', 'seo_keywords')
    readonly_fields = ('approved_at', 'approved_by')
    fieldsets = (('Content', {'fields': ('title','slug','excerpt','body','image','static_image_path','published_at')}), ('Approval', {'fields': ('approval_status','is_published','review_notes','approved_at','approved_by')}), ('SEO', {'fields': ('seo_title','seo_description','seo_keywords')}))
    actions = ['approve_selected', 'publish_selected', 'archive_selected']
    @admin.action(description='Approve selected news posts')
    def approve_selected(self, request, queryset): queryset.update(approval_status=ApprovalStatus.APPROVED, approved_by=request.user, approved_at=timezone.now())
    @admin.action(description='Publish selected news posts')
    def publish_selected(self, request, queryset): queryset.update(approval_status=ApprovalStatus.PUBLISHED, is_published=True, approved_by=request.user, approved_at=timezone.now())
    @admin.action(description='Archive selected news posts')
    def archive_selected(self, request, queryset): queryset.update(approval_status=ApprovalStatus.ARCHIVED, is_published=False)
@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'gallery_category', 'approval_status', 'duration_label', 'sort_order', 'is_homepage_featured', 'is_featured', 'is_active')
    list_editable = ('sort_order', 'is_homepage_featured', 'is_featured', 'is_active')
    list_filter = ('gallery_category', 'category', 'approval_status', 'is_homepage_featured', 'is_featured', 'is_active')
    search_fields = ('title', 'description', 'story_summary', 'static_video_path', 'youtube_url', 'seo_keywords')
    readonly_fields = ('approved_at', 'approved_by')
    fieldsets = (('Story', {'fields': ('title', 'category', 'gallery_category', 'description', 'story_summary', 'duration_label')}), ('Media source', {'fields': ('youtube_url', 'static_video_path', 'poster_static_path')}), ('Approval', {'fields': ('approval_status','review_notes','approved_at','approved_by')}), ('SEO', {'fields': ('seo_title','seo_description','seo_keywords')}), ('Publishing', {'fields': ('published_at', 'sort_order', 'is_homepage_featured', 'is_featured', 'is_active')}))
    actions = ['approve_selected', 'publish_selected', 'archive_selected']
    @admin.action(description='Approve selected videos')
    def approve_selected(self, request, queryset): queryset.update(approval_status=ApprovalStatus.APPROVED, approved_by=request.user, approved_at=timezone.now())
    @admin.action(description='Publish selected videos')
    def publish_selected(self, request, queryset): queryset.update(approval_status=ApprovalStatus.PUBLISHED, approved_by=request.user, approved_at=timezone.now(), is_active=True)
    @admin.action(description='Archive selected videos')
    def archive_selected(self, request, queryset): queryset.update(approval_status=ApprovalStatus.ARCHIVED, is_active=False)
@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ('title', 'sort_order', 'is_public'); list_editable = ('sort_order', 'is_public')
@admin.register(DonationAccount)
class DonationAccountAdmin(admin.ModelAdmin):
    list_display = ('title', 'bank_name', 'account_name', 'show_on_homepage', 'is_active', 'sort_order', 'updated_at')
    list_editable = ('show_on_homepage', 'is_active', 'sort_order')
    list_filter = ('is_active', 'show_on_homepage', 'bank_name')
    search_fields = ('title', 'account_name', 'bank_name', 'branch_name', 'account_number')
    fieldsets = (
        ('Publishing', {'fields': ('title', 'show_on_homepage', 'is_active', 'sort_order')}),
        ('Trust account details', {'fields': ('account_name', 'bank_name', 'branch_name', 'account_number', 'branch_or_bsb_code', 'swift_code')}),
        ('Donation instructions', {'fields': ('payment_reference_hint', 'instructions', 'confirmation_document')}),
    )
@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'start_date', 'location', 'is_public'); list_filter = ('is_public', 'start_date')
@admin.register(GalleryItem)
class GalleryItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'gallery_category', 'sort_order', 'is_active'); list_filter = ('gallery_category',); list_editable = ('sort_order', 'is_active')
    fields = ('title', 'image', 'static_image_path', 'gallery_category', 'caption', 'sort_order', 'is_active')
@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ('question', 'sort_order', 'is_active'); list_editable = ('sort_order', 'is_active'); search_fields = ('question', 'answer')
