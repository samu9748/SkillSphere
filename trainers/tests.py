from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from trainers.models import Trainer

User = get_user_model()


class TrainerDashboardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="trainer",
            email="trainer@example.com",
            password="S3cure!LongPass2026",
            role="trainer",
        )
        self.trainer = Trainer.objects.create(
            user=self.user,
            trainer_id="TR900",
            full_name="Test Trainer",
            email="trainer@example.com",
            phone="9876543210",
            gender="Male",
            specialization="Django",
            qualification="MCA",
            experience=5,
            joining_date=date(2020, 1, 1),
            address="Pune",
        )
        self.url = reverse("trainer_dashboard")

    def test_trainer_can_open_dashboard(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Trainer")

    def test_student_cannot_open_trainer_dashboard(self):
        student = User.objects.create_user(
            username="student",
            email="student@example.com",
            password="S3cure!LongPass2026",
            role="student",
        )
        self.client.force_login(student)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

from courses.models import Course, Enrollment
from students.models import Student
from datetime import date

class TrainerManagementTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='trainer-manager', email='trainer-manager@example.com', password='S3cure!LongPass2026', role='trainer')
        self.trainer = Trainer.objects.create(user=self.user, trainer_id='TRMGR1', full_name='Trainer Manager', email='trainer-manager@example.com', phone='9876543210', gender='Male', specialization='Python', qualification='MCA', experience=4, joining_date=date(2020,1,1), address='Pune')
        self.client.force_login(self.user)

    def course_payload(self, **overrides):
        data = {'course_id':'TRCOURSE1','course_name':'Django Mastery','description':'Django course','duration':'3 months','fees':'5000.00','start_date':'2026-01-01','end_date':'2026-04-01','status':'active'}
        data.update(overrides); return data

    def test_trainer_can_create_course_assigned_to_self(self):
        response = self.client.post(reverse('trainer_course_create'), self.course_payload())
        self.assertRedirects(response, reverse('trainer_dashboard'))
        self.assertEqual(Course.objects.get(course_id='TRCOURSE1').trainer, self.trainer)

    def test_trainer_cannot_edit_another_trainers_course(self):
        other_user = User.objects.create_user(username='othertrainer', email='othertrainer@example.com', password='S3cure!LongPass2026', role='trainer')
        other = Trainer.objects.create(user=other_user, trainer_id='TROTHER1', full_name='Other Trainer', email='othertrainer@example.com', phone='9876543211', gender='Male', specialization='Java', qualification='MCA', experience=3, joining_date=date(2020,1,1), address='Pune')
        course = Course.objects.create(course_id='OTHERCOURSE', course_name='Other Course', description='x', duration='2 months', fees='1000', trainer=other, start_date=date(2026,1,1), end_date=date(2026,3,1), status='active')
        response = self.client.get(reverse('trainer_course_edit', args=[course.pk]))
        self.assertEqual(response.status_code, 404)

    def test_trainer_can_update_assigned_student_progress(self):
        student_user = User.objects.create_user(username='progressstudent', email='progressstudent@example.com', password='S3cure!LongPass2026', role='student')
        student = Student.objects.create(user=student_user, student_id='STPROG1', full_name='Progress Student', email='progressstudent@example.com', phone='9876543212', gender='Male', date_of_birth=date(2000,1,1), address='Pune', enrollment_date=date.today(), qualification='BCA')
        course = Course.objects.create(course_id='PROGRESS1', course_name='Progress Course', description='x', duration='2 months', fees='1000', trainer=self.trainer, start_date=date(2026,1,1), end_date=date(2026,3,1), status='active')
        enrollment = Enrollment.objects.create(student=student, course=course)
        response = self.client.post(reverse('trainer_update_progress', args=[enrollment.pk]), {'progress':'100'})
        self.assertRedirects(response, reverse('trainer_dashboard'))
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.progress, 100)
        self.assertEqual(enrollment.status, 'completed')

from rest_framework.test import APIClient
from django.urls import reverse as url_reverse

class TrainerCourseAPITests(TestCase):
    def test_trainer_can_create_course_through_jwt_protected_api(self):
        user = User.objects.create_user(username='trainer-api', email='trainer-api@example.com', password='S3cure!LongPass2026', role='trainer')
        trainer = Trainer.objects.create(user=user, trainer_id='TRAPI1', full_name='API Trainer', email='trainer-api@example.com', phone='9876543213', gender='Male', specialization='Python', qualification='MCA', experience=2, joining_date=date(2021,1,1), address='Pune')
        client = APIClient(); client.force_authenticate(user)
        response = client.post(url_reverse('api_course_list'), {'course_id':'APITRAINER1','course_name':'Trainer API Course','description':'API create','duration':'2 months','fees':'1500','start_date':'2026-01-01','end_date':'2026-03-01','status':'active'}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Course.objects.get(course_id='APITRAINER1').trainer, trainer)
