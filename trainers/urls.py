from django.urls import path
from . import views
urlpatterns = [
    path('dashboard/', views.trainer_dashboard, name='trainer_dashboard'),
    path('courses/add/', views.trainer_course_create, name='trainer_course_create'),
    path('courses/<int:course_id>/edit/', views.trainer_course_edit, name='trainer_course_edit'),
    path('enrollments/<int:enrollment_id>/progress/', views.update_student_progress, name='trainer_update_progress'),
]
