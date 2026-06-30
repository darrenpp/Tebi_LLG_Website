from django.urls import path
from . import views
app_name = 'helpdesk'
urlpatterns = [path('', views.helpdesk_page, name='helpdesk'), path('api/chat/', views.chat_api, name='chat_api')]


