from django.urls import path
from .api_views import CourseAPIListCreate, CourseAPIDetail
urlpatterns = [
    path('courses/', CourseAPIListCreate.as_view(), name='api_course_list'),
    path('courses/<int:pk>/', CourseAPIDetail.as_view(), name='api_course_detail'),
]
