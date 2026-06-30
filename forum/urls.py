from django.urls import path
from . import views
app_name = 'forum'
urlpatterns = [path('', views.topic_list, name='topic_list'), path('new/', views.create_topic, name='create_topic'), path('<int:pk>-<slug:slug>/', views.topic_detail, name='topic_detail'), path('<int:pk>-<slug:slug>/reply/', views.add_reply, name='add_reply')]

