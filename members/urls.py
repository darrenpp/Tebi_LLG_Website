from django.urls import path

from . import views


app_name = 'members'

urlpatterns = [
    path('signup/', views.signup, name='signup'),
    path('wards/', views.ward_directory, name='ward_directory'),
    path('api/mobile/census/bootstrap/', views.mobile_census_bootstrap, name='mobile_census_bootstrap'),
    path('api/mobile/census/records/', views.mobile_census_records, name='mobile_census_records'),
]
