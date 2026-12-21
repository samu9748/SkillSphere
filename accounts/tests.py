from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.core import mail
from django.core import signing
from django.contrib.admin.sites import AdminSite
from django.urls import reverse

from students.models import Student
from trainers.models import Trainer

User = get_user_model()


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SignupTests(TestCase):
    def setUp(self):
        self.url = reverse("signup")
        self.base_data = {
            "full_name": "Aarav Patil",
            "email": "aarav.patil@example.com",
            "phone": "9876543210",
            "password": "S3cure!LongPass2026",
            "confirm_password": "S3cure!LongPass2026",
        }

    def test_student_signup_creates_user_and_profile(self):
        data = {
            **self.base_data,
            "role": "student",
            "gender": "Male",
            "date_of_birth": "2001-04-12",
            "address": "Pune",
            "qualification": "BCA",
        }
        response = self.client.post(self.url, data)
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(email="aarav.patil@example.com")
        self.assertEqual(user.role, "student")
        self.assertFalse(user.is_active)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(user.student_profile.full_name, "Aarav Patil")
        self.assertEqual(Student.objects.count(), 1)

    def test_trainer_signup_creates_user_and_profile(self):
        data = {
            **self.base_data,
            "role": "trainer",
            "trainer_gender": "Female",
            "specialization": "Python Development",
            "trainer_qualification": "MCA",
            "experience": "4",
            "joining_date": "2020-01-15",
            "trainer_address": "Pune",
        }
        response = self.client.post(self.url, data)
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(email="aarav.patil@example.com")
        self.assertEqual(user.role, "trainer")
        self.assertEqual(user.trainer_profile.specialization, "Python Development")
        self.assertEqual(Trainer.objects.count(), 1)

    def test_missing_student_details_do_not_create_orphan_user(self):
        data = {**self.base_data, "role": "student"}
        response = self.client.post(self.url, data)
        self.assertRedirects(response, reverse("signup"))
        self.assertFalse(User.objects.filter(email="aarav.patil@example.com").exists())
        self.assertEqual(Student.objects.count(), 0)

    def test_weak_password_is_rejected(self):
        data = {
            **self.base_data,
            "role": "student",
            "gender": "Male",
            "date_of_birth": "2001-04-12",
            "address": "Pune",
            "qualification": "BCA",
            "password": "password",
            "confirm_password": "password",
        }
        response = self.client.post(self.url, data)
        self.assertRedirects(response, reverse("signup"))
        self.assertFalse(User.objects.filter(email="aarav.patil@example.com").exists())

    def test_invalid_gender_is_rejected(self):
        data = {
            **self.base_data,
            "role": "student",
            "gender": "Unknown",
            "date_of_birth": "2001-04-12",
            "address": "Pune",
            "qualification": "BCA",
        }
        self.client.post(self.url, data)
        self.assertFalse(User.objects.filter(email="aarav.patil@example.com").exists())

    def test_future_date_of_birth_is_rejected(self):
        data = {
            **self.base_data,
            "role": "student",
            "gender": "Male",
            "date_of_birth": "2099-01-01",
            "address": "Pune",
            "qualification": "BCA",
        }
        self.client.post(self.url, data)
        self.assertFalse(User.objects.filter(email="aarav.patil@example.com").exists())


class LogoutMethodTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="logoutuser",
            email="logout@example.com",
            password="S3cure!LongPass2026",
            role="student",
        )
        self.url = reverse("logout")

    def test_logout_rejects_get(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)

    def test_logout_works_with_post(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url)
        self.assertRedirects(response, reverse("login"))

class PasswordResetTests(TestCase):
    def test_password_reset_form_is_available(self):
        response = self.client.get(reverse('password_reset'))
        self.assertEqual(response.status_code, 200)

    def test_jwt_refresh_endpoint_is_available(self):
        response = self.client.post(reverse('token_refresh'), {}, content_type='application/json')
        self.assertEqual(response.status_code, 400)


class EmailVerificationTests(TestCase):
    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_verification_link_activates_user(self):
        user = User.objects.create_user(username='verifyme', email='verifyme@example.com', password='S3cure!LongPass2026', is_active=False)
        token = signing.dumps(user.pk, salt='skillsphere.email-verification')
        response = self.client.get(reverse('verify_email', kwargs={'token': token}))
        self.assertRedirects(response, reverse('login'))
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_expired_or_invalid_verification_link_is_rejected(self):
        response = self.client.get(reverse('verify_email', kwargs={'token':'invalid-token'}))
        self.assertRedirects(response, reverse('login'))

class AdminDashboardTests(TestCase):
    def test_staff_can_open_management_dashboard(self):
        admin_user = User.objects.create_superuser(username='siteadmin', email='admin@example.com', password='S3cure!LongPass2026')
        self.client.force_login(admin_user)
        response = self.client.get(reverse('management_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'SkillSphere Admin Dashboard')

    def test_non_staff_cannot_open_management_dashboard(self):
        student = User.objects.create_user(username='ordinary', email='ordinary@example.com', password='S3cure!LongPass2026', role='student')
        self.client.force_login(student)
        response = self.client.get(reverse('management_dashboard'))
        self.assertEqual(response.status_code, 302)

class PasswordResetWorkflowTests(TestCase):
    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_password_reset_request_sends_email(self):
        User.objects.create_user(username='resetuser', email='resetuser@example.com', password='S3cure!LongPass2026', is_active=True)
        response = self.client.post(reverse('password_reset'), {'email':'resetuser@example.com'})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/reset/', mail.outbox[0].body)

class UnverifiedLoginTests(TestCase):
    def test_unverified_account_cannot_login(self):
        User.objects.create_user(username='unverified', email='unverified@example.com', password='S3cure!LongPass2026', is_active=False)
        response = self.client.post(reverse('login'), {'email':'unverified@example.com', 'password':'S3cure!LongPass2026'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
