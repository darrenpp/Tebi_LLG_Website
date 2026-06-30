from django.contrib import admin
from django.contrib.auth.models import User
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import Profile, Ward

@admin.register(Ward)
class WardAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'member_count', 'is_active')
    list_editable = ('name', 'is_active')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)

    def member_count(self, obj):
        return obj.members.count()

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'ward_name', 'phone', 'receives_updates', 'created_at')
    list_filter = ('role', 'ward_ref', 'receives_updates')
    search_fields = ('user__username', 'user__email', 'ward_ref__name', 'ward', 'phone')
    autocomplete_fields = ('ward_ref',)

class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    extra = 0
    fk_name = 'user'

try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = (ProfileInline,)
    list_display = ('username', 'email', 'first_name', 'last_name', 'is_staff', 'ward_display')
    list_select_related = ('profile__ward_ref',)

    def ward_display(self, obj):
        profile = getattr(obj, 'profile', None)
        return profile.ward_name if profile else ''
