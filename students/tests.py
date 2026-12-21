from datetime import date
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from students.models import Student

User = get_user_model()

class StudentProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='student-edit', email='student-edit@example.com', password='S3cure!LongPass2026', role='student', first_name='Old Name')
        self.student = Student.objects.create(user=self.user, student_id='STEDIT1', full_name='Old Name', email='student-edit@example.com', phone='9876543210', gender='Male', date_of_birth=date(2001, 1, 1), address='Pune', enrollment_date=date.today(), qualification='BCA')
        self.url = reverse('student_edit_profile')

    def test_student_can_update_profile_and_user_contact_details(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, {'full_name':'New Name','email':'new.student@example.com','phone':'9123456789','gender':'Female','date_of_birth':'2001-01-01','address':'Mumbai','qualification':'MCA'})
        self.assertRedirects(response, reverse('dashboard'))
        self.student.refresh_from_db(); self.user.refresh_from_db()
        self.assertEqual(self.student.full_name, 'New Name')
        self.assertEqual(self.user.email, 'new.student@example.com')
        self.assertEqual(self.user.phone, '9123456789')

    def test_non_student_cannot_edit_student_profile(self):
        trainer = User.objects.create_user(username='notstudent', email='notstudent@example.com', password='S3cure!LongPass2026', role='trainer')
        self.client.force_login(trainer)
        self.assertEqual(self.client.get(self.url).status_code, 302)
