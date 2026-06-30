from django.urls import path
from . import views
app_name = 'content'
urlpatterns = [
    path('programs/', views.program_list, name='program_list'), path('programs/<slug:slug>/', views.program_detail, name='program_detail'),
    path('youth-development/', views.youth_development, name='youth_development'), path('news/', views.news_list, name='news_list'),
    path('news/<slug:slug>/', views.news_detail, name='news_detail'), path('gallery/', views.gallery, name='gallery'), path('videos/', views.video_list, name='video_list'), path('documents/', views.document_list, name='document_list'),
]

