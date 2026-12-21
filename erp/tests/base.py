import shutil
import tempfile
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from courses.models import Course, Enrollment
from students.models import Student
from trainers.models import Trainer

User = get_user_model()
PW = "S3cure!LongPass2026"
_MEDIA = tempfile.mkdtemp(prefix="ss-test-media-")


def make_student(username, name=None, with_user=True):
    user = User.objects.create_user(username, f"{username}@example.com", PW, role="student") if with_user else None
    n = Student.objects.count() + 1
    return Student.objects.create(
        user=user, student_id=f"ST9{n:03d}", full_name=name or username.title(), email=f"{username}@example.com",
        phone="9876543210", gender="Male", date_of_birth=date(2000, 1, 1), address="Pune",
        enrollment_date=date.today(), qualification="B.Tech")


def make_trainer(username):
    user = User.objects.create_user(username, f"{username}@example.com", PW, role="trainer")
    n = Trainer.objects.count() + 1
    return Trainer.objects.create(
        user=user, trainer_id=f"TR9{n:03d}", full_name=username.title(), email=f"{username}@example.com",
        phone="9876500000", gender="Female", specialization="Python", qualification="M.Tech", experience=5,
        joining_date=date(2020, 1, 1), address="Mumbai")


@override_settings(MEDIA_ROOT=_MEDIA)
class ERPTestCase(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()

    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user("admin1", "admin1@example.com", PW, role="admin", is_staff=True)
        self.trainer = make_trainer("trainer1")
        self.trainer2 = make_trainer("trainer2")
        self.student = make_student("student1")
        self.student2 = make_student("student2")
        self.course = Course.objects.create(
            course_id="PY101", course_name="Python Full Stack", description="d", duration="6 months", fees="10000",
            trainer=self.trainer, start_date=date.today() - timedelta(days=30),
            end_date=date.today() + timedelta(days=150), status="active")
        self.course2 = Course.objects.create(
            course_id="JS101", course_name="JavaScript", description="d", duration="3 months", fees="5000",
            trainer=self.trainer2, start_date=date.today(), end_date=date.today() + timedelta(days=90),
            status="active")

    # helpers ------------------------------------------------------------
    def as_user(self, user):
        self.client.force_authenticate(user)
        return self.client

    def u(self, name, **kwargs):
        return reverse(name, kwargs={"version": "v1", **kwargs})

    def enroll(self, student, course, status="enrolled", progress=0):
        return Enrollment.objects.create(student=student, course=course, status=status, progress=progress)

    @staticmethod
    def results(response):
        data = response.data
        return data["results"] if isinstance(data, dict) and "results" in data else data


def cleanup_media():
    shutil.rmtree(_MEDIA, ignore_errors=True)
