from datetime import date

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from students.models import Student
from courses.models import Course, Enrollment


User = get_user_model()


class CourseEnrollmentTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="student1",
            email="student1@example.com",
            password="TestPass@123",
            role="student"
        )

        self.student = Student.objects.create(
            user=self.user,
            student_id="ST001",
            full_name="Test Student",
            email="student1@example.com",
            phone="9876543210",
            gender="Male",
            date_of_birth=date(2000, 1, 1),
            address="Pune",
            enrollment_date=date.today(),
            qualification="Graduate"
        )

        self.course = Course.objects.create(
            course_id="CRS001",
            course_name="Python Full Stack",
            description="Python and Django course",
            duration="6 Months",
            fees="15000.00",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 6, 30),
            status="active"
        )

        self.available_url = reverse("available_courses")
        self.enroll_url = reverse(
            "enroll_course",
            args=[self.course.pk]
        )

        self.client.force_login(self.user)

    def test_student_can_view_available_courses(self):
        response = self.client.get(self.available_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Python Full Stack")

    def test_student_can_enroll_in_active_course(self):
        response = self.client.post(self.enroll_url)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Enrollment.objects.filter(
                student=self.student,
                course=self.course,
                status="enrolled"
            ).exists()
        )

    def test_duplicate_enrollment_is_prevented(self):
        self.client.post(self.enroll_url)
        self.client.post(self.enroll_url)

        self.assertEqual(
            Enrollment.objects.filter(
                student=self.student,
                course=self.course
            ).count(),
            1
        )

    def test_cancelled_enrollment_can_be_reactivated(self):
        Enrollment.objects.create(
            student=self.student,
            course=self.course,
            status="cancelled"
        )

        self.client.post(self.enroll_url)

        enrollment = Enrollment.objects.get(
            student=self.student,
            course=self.course
        )

        self.assertEqual(enrollment.status, "enrolled")

    def test_student_cannot_enroll_in_inactive_course(self):
        self.course.status = "inactive"
        self.course.save()

        response = self.client.post(self.enroll_url)

        self.assertEqual(response.status_code, 404)
        self.assertFalse(
            Enrollment.objects.filter(
                student=self.student,
                course=self.course
            ).exists()
        )

    def test_non_student_cannot_view_available_courses(self):
        trainer_user = User.objects.create_user(
            username="trainer1",
            email="trainer1@example.com",
            password="TestPass@123",
            role="trainer"
        )

        self.client.force_login(trainer_user)
        response = self.client.get(self.available_url)

        self.assertEqual(response.status_code, 302)

    def test_non_student_cannot_enroll(self):
        trainer_user = User.objects.create_user(
            username="trainer2",
            email="trainer2@example.com",
            password="TestPass@123",
            role="trainer"
        )

        self.client.force_login(trainer_user)
        response = self.client.post(self.enroll_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Enrollment.objects.count(), 0)

    def test_enrollment_duplicate_database_constraint(self):
        Enrollment.objects.create(
            student=self.student,
            course=self.course
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Enrollment.objects.create(
                    student=self.student,
                    course=self.course
                )

    def test_progress_above_100_is_invalid(self):
        enrollment = Enrollment(
            student=self.student,
            course=self.course,
            progress=101
        )

        with self.assertRaises(ValidationError):
            enrollment.full_clean()

    def test_progress_below_zero_is_invalid(self):
        enrollment = Enrollment(
            student=self.student,
            course=self.course,
            progress=-1
        )

        with self.assertRaises(ValidationError):
            enrollment.full_clean()

class CourseDatabaseConstraintTests(TestCase):
    def test_negative_course_fee_is_rejected_by_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Course.objects.create(course_id='NEGFEES', course_name='Negative Fees', description='x', duration='1 month', fees='-1.00', start_date=date(2026,1,1), end_date=date(2026,2,1), status='active')

    def test_course_end_date_before_start_date_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Course.objects.create(course_id='BADDATES', course_name='Bad Dates', description='x', duration='1 month', fees='100.00', start_date=date(2026,3,1), end_date=date(2026,2,1), status='active')

    def test_progress_over_100_is_rejected_by_database(self):
        user = User.objects.create_user(username='constraintstudent', email='constraintstudent@example.com', password='S3cure!LongPass2026', role='student')
        student = Student.objects.create(user=user, student_id='STCONSTR1', full_name='Constraint Student', email='constraintstudent@example.com', phone='9876543214', gender='Male', date_of_birth=date(2000,1,1), address='Pune', enrollment_date=date.today(), qualification='BCA')
        course = Course.objects.create(course_id='CONSTRCOURSE', course_name='Constraint Course', description='x', duration='1 month', fees='100.00', start_date=date(2026,1,1), end_date=date(2026,2,1), status='active')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Enrollment.objects.create(student=student, course=course, progress=101)
