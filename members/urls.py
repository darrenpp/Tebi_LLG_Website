from django.urls import path
from . import views
app_name = 'members'
urlpatterns = [path('signup/', views.signup, name='signup'), path('wards/', views.ward_directory, name='ward_directory')]
