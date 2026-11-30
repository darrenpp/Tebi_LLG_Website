from django.urls import path
from . import views

app_name = 'core'
urlpatterns = [
    path('', views.home, name='home'), path('about/', views.about, name='about'), path('contact/', views.contact, name='contact'),
    path('gofundme/', views.fundraising, name='fundraising'),
    path('offline/', views.offline, name='offline'),
    path('service-worker.js', views.service_worker, name='service_worker'),
    path('privacy/', views.privacy, name='privacy'), path('terms/', views.terms, name='terms'),
    path('healthz/', views.healthz, name='healthz'), path('robots.txt', views.robots_txt, name='robots_txt'), path('sitemap.xml', views.sitemap_xml, name='sitemap_xml'),
]
