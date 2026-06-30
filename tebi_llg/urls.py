from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from members.views import RateLimitedLoginView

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
    path('accounts/login/', RateLimitedLoginView.as_view(), name='login'),
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
