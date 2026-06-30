from django.contrib import admin
from .models import HelpdeskMessage
@admin.register(HelpdeskMessage)
class HelpdeskMessageAdmin(admin.ModelAdmin):
    list_display = ('user_message', 'source', 'created_at')
    list_filter = ('source', 'created_at')
    search_fields = ('user_message', 'assistant_reply')
    readonly_fields = ('user_message', 'assistant_reply', 'source', 'created_at')

