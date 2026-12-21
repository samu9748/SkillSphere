from django.urls import path
from . import views
urlpatterns = [path('profile/edit/', views.edit_profile, name='student_edit_profile')]
