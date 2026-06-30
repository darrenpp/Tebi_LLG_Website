from django.contrib import admin
from .models import Category, Reply, Topic
@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'sort_order', 'is_active'); list_editable = ('sort_order', 'is_active'); prepopulated_fields = {'slug': ('name',)}
class ReplyInline(admin.TabularInline):
    model = Reply; extra = 0; fields = ('author', 'body', 'status', 'created_at'); readonly_fields = ('created_at',)
@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'category', 'status', 'updated_at'); list_filter = ('status', 'category'); search_fields = ('title', 'body', 'author__username'); prepopulated_fields = {'slug': ('title',)}; inlines = [ReplyInline]; actions = ['approve_topics']
    @admin.action(description='Approve selected topics')
    def approve_topics(self, request, queryset): queryset.update(status=Topic.Status.APPROVED)
@admin.register(Reply)
class ReplyAdmin(admin.ModelAdmin):
    list_display = ('topic', 'author', 'status', 'created_at'); list_filter = ('status', 'created_at'); search_fields = ('body', 'author__username', 'topic__title'); actions = ['approve_replies']
    @admin.action(description='Approve selected replies')
    def approve_replies(self, request, queryset): queryset.update(status=Reply.Status.APPROVED)

