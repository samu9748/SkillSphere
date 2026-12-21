
from django.urls import path
from . import views

urlpatterns = [
    path('available/', views.available_courses, name='available_courses'),
    path('enroll/<int:course_id>/', views.enroll_course, name='enroll_course'),
]
