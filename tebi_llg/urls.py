from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from members.views import (
    RateLimitedLoginView,
    system_admin_add_knowledge,
    system_admin_assistant,
    system_admin_assistant_feedback,
    system_admin_dashboard,
    system_admin_export,
    system_admin_generate_report,
    system_admin_login,
    system_admin_logout,
    system_admin_prepare_training_batch,
)

ADMIN_SITE_NAME = 'Tebi Community Youth Development Foundation Inc'
admin.site.site_header = ADMIN_SITE_NAME
admin.site.site_title = ADMIN_SITE_NAME
admin.site.index_title = ADMIN_SITE_NAME

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
    path('', include('content.urls')),
    path('forum/', include('forum.urls')),
    path('members/', include('members.urls')),
    path('helpdesk/', include('helpdesk.urls')),
    path('system-admin/login/', system_admin_login, name='system_admin_login'),
    path('system-admin/logout/', system_admin_logout, name='system_admin_logout'),
    path('system-admin/', system_admin_dashboard, name='system_admin_dashboard'),
    path('system-admin/generate/', system_admin_generate_report, name='system_admin_generate_report'),
    path('system-admin/knowledge/add/', system_admin_add_knowledge, name='system_admin_add_knowledge'),
    path('system-admin/training/prepare/', system_admin_prepare_training_batch, name='system_admin_prepare_training_batch'),
    path('system-admin/export/<str:export_format>/', system_admin_export, name='system_admin_export'),
    path('system-admin/assistant/', system_admin_assistant, name='system_admin_assistant'),
    path('system-admin/assistant/feedback/', system_admin_assistant_feedback, name='system_admin_assistant_feedback'),
    path('accounts/login/', RateLimitedLoginView.as_view(), name='login'),
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
