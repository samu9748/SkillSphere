"""Create demo ERP data (batches, payments, enquiries, companies, jobs) for local development."""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from courses.models import Course, Enrollment
from erp.models import Batch, Company, Enquiry, JobPosting, Payment
from students.models import Student


class Command(BaseCommand):
    help = "Seed demo ERP data. Run seed_data first. Only allowed when DEBUG=True."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_erp is for development only (DJANGO_DEBUG must be True).")
        User = get_user_model()
        admin, created = User.objects.get_or_create(
            username="demo_admin",
            defaults={"email": "admin@skillsphere.local", "role": "admin", "is_staff": True, "is_superuser": True})
        if created:
            admin.set_password("Demo@Admin2026!")
            admin.save()
        today = timezone.localdate()
        courses = list(Course.objects.all()[:3])
        students = list(Student.objects.all()[:10])
        if not courses or not students:
            raise CommandError("Run `python manage.py seed_data` first.")
        for i, course in enumerate(courses, 1):
            batch, _ = Batch.objects.get_or_create(
                code=f"B-DEMO-{i}", defaults=dict(
                    name=f"{course.course_name} - Morning", course=course, trainer=course.trainer,
                    start_date=today - timedelta(days=15), end_date=today + timedelta(days=90),
                    capacity=20, status="running", schedule="Mon-Fri 10:00-12:00"))
            for st in students[: 3 + i]:
                Enrollment.objects.get_or_create(student=st, course=course)
                batch.students.add(st)
                if not Payment.objects.filter(student=st, course=course).exists():
                    Payment.objects.create(student=st, course=course, amount=course.fees / 2, method="upi",
                                           recorded_by=admin)
        for name, email in [("Priya Nair", "priya@example.com"), ("Karan Mehta", "karan@example.com")]:
            Enquiry.objects.get_or_create(email=email, defaults=dict(
                full_name=name, phone="9000000000", course_interest=courses[0], source="website"))
        company, _ = Company.objects.get_or_create(name="Acme Technologies", defaults={"industry": "IT", "location": "Pune"})
        JobPosting.objects.get_or_create(company=company, title="Junior Python Developer", defaults=dict(
            job_type="full_time", location="Pune", skills_required="Python, Django, SQL",
            deadline=today + timedelta(days=30), created_by=admin))
        self.stdout.write(self.style.SUCCESS("Demo ERP data created. Login: admin@skillsphere.local / Demo@Admin2026!"))
