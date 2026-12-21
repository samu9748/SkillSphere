from datetime import date
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from .models import Course
from trainers.models import Trainer

User = get_user_model()

class CourseAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='api-student', email='api-student@example.com', password='S3cure!LongPass2026', role='student')
        self.course = Course.objects.create(course_id='API001', course_name='API Course', description='API description', duration='2 months', fees='1000', start_date=date(2026,1,1), end_date=date(2026,3,1), status='active')
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_authenticated_student_can_list_active_courses(self):
        response = self.client.get(reverse('api_course_list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_student_cannot_create_course(self):
        response = self.client.post(reverse('api_course_list'), {'course_id':'NOPE','course_name':'Nope','description':'x','duration':'1 month','fees':'100','start_date':'2026-01-01','end_date':'2026-02-01','status':'active'}, format='json')
        self.assertEqual(response.status_code, 403)

    def test_jwt_token_endpoint_issues_access_token(self):
        response = self.client.post(reverse('token_obtain_pair'), {'username':self.user.username,'password':'S3cure!LongPass2026'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
