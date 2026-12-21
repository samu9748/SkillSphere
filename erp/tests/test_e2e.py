"""End-to-end journey over the real HTTP API (task 184): one student from sign-up to placement."""
import re
from datetime import date, timedelta

from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from courses.models import Course
from erp.models import Company, JobPosting
from trainers.models import Trainer

from .base import PW, User, make_trainer


class FullJourneyTests(APITestCase):
    def setUp(self):
        cache.clear()

    def api(self, token=None):
        c = APIClient()
        if token:
            c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return c

    def login(self, email, password=PW):
        r = self.api().post("/api/v1/auth/login/", {"email": email, "password": password}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["access"]

    @override_settings(MEDIA_ROOT="/tmp/ss-e2e-media")
    def test_student_from_signup_to_placement(self):
        admin = User.objects.create_user("boss", "boss@example.com", PW, role="admin", is_staff=True)
        trainer = make_trainer("coach")
        course = Course.objects.create(course_id="E2E1", course_name="Full Stack", description="d", duration="6m", fees="12000",
                                       trainer=trainer, start_date=date.today(), end_date=date.today() + timedelta(days=120),
                                       status="active")
        # 1. register and verify email through the link that was actually emailed
        reg = {"role": "student", "full_name": "Meera Iyer", "email": "meera@example.com", "phone": "9876501234",
               "password": PW, "gender": "Female", "date_of_birth": "2001-04-04", "address": "Pune", "qualification": "B.Sc"}
        self.assertEqual(self.api().post("/api/v1/auth/register/", reg, format="json").status_code, 201)
        self.assertEqual(self.api().post("/api/v1/auth/login/", {"email": "meera@example.com", "password": PW}, format="json").status_code, 401)
        link = re.search(r"http://testserver(/verify-email/\S+/)", mail.outbox[0].body).group(1)
        self.assertEqual(self.client.get(link).status_code, 302)
        student_tok = self.login("meera@example.com")
        admin_tok, trainer_tok = self.login("boss@example.com"), self.login("coach@example.com")

        # 2. enroll, admin builds a batch and adds her
        enr = self.api(student_tok).post("/api/v1/enrollments/", {"course": course.id}, format="json")
        self.assertEqual(enr.status_code, 201)
        batch = self.api(admin_tok).post("/api/v1/batches/", {
            "code": "E2E-B1", "name": "Weekday", "course": course.id, "trainer": trainer.id,
            "start_date": str(date.today()), "end_date": str(date.today() + timedelta(days=100)), "capacity": 5,
            "status": "running"}, format="json")
        self.assertEqual(batch.status_code, 201, batch.data)
        sid = self.api(student_tok).get("/api/v1/students/me/").data["id"]
        self.assertEqual(self.api(admin_tok).post(f"/api/v1/batches/{batch.data['id']}/add-students/", {"student_ids": [sid]}, format="json").status_code, 200)

        # 3. trainer marks attendance; student sees 100%
        att = self.api(trainer_tok).post("/api/v1/attendance/bulk/", {
            "batch": batch.data["id"], "records": [{"student": sid, "status": "present"}]}, format="json")
        self.assertEqual(att.data["marked"], 1)
        self.assertEqual(self.api(student_tok).get("/api/v1/attendance/summary/").data[0]["percentage"], 100.0)

        # 4. admin records fees; due decreases
        for amount in ("5000", "7000"):
            self.assertEqual(self.api(admin_tok).post("/api/v1/payments/", {"student": sid, "course": course.id, "amount": amount, "method": "upi"}, format="json").status_code, 201)
        due = self.api(student_tok).get("/api/v1/payments/summary/").data["courses"][0]["due"]
        self.assertEqual(due, "0.00")

        # 5. exam + result
        exam = self.api(trainer_tok).post("/api/v1/exams/", {"course": course.id, "title": "Final", "exam_date": "2026-12-01", "total_marks": 100, "pass_marks": 40}, format="json")
        res = self.api(trainer_tok).post("/api/v1/exam-results/", {"exam": exam.data["id"], "student": sid, "marks_obtained": "91"}, format="json")
        self.assertEqual((res.data["grade"], res.data["passed"]), ("A+", True))

        # 6. complete the course, get a certificate (PDF generated, verifiable publicly)
        self.api(trainer_tok).post(f"/api/v1/enrollments/{enr.data['id']}/progress/", {"progress": 100}, format="json")
        cert = self.api(trainer_tok).post("/api/v1/certificates/issue/", {"enrollment": enr.data["id"]}, format="json")
        self.assertEqual(cert.status_code, 201, cert.data)
        self.assertTrue(cert.data["file"].endswith(".pdf"))
        self.assertTrue(self.api().get("/api/v1/certificates/verify/", {"number": cert.data["certificate_no"]}).data["valid"])

        # 7. placement: apply -> shortlisted -> selected creates a placement record
        company = Company.objects.create(name="Globex")
        job = JobPosting.objects.create(company=company, title="Backend Dev")
        app = self.api(student_tok).post("/api/v1/applications/", {"job": job.id}, format="json")
        self.assertEqual(app.status_code, 201)
        self.api(admin_tok).post(f"/api/v1/applications/{app.data['id']}/set-status/", {"status": "selected"}, format="json")
        placements = self.api(student_tok).get("/api/v1/placements/").data["results"]
        self.assertEqual([p["company_name"] for p in placements], ["Globex"])

        # 8. admin dashboard reflects everything; audit trail recorded the admin's actions
        stats = self.api(admin_tok).get("/api/v1/reports/dashboard/").data
        self.assertEqual((stats["revenue_total"], stats["placements"], stats["certificates_issued"]), ("12000.00", 1, 1))
        logs = self.api(admin_tok).get("/api/v1/audit-logs/", {"model_label": "erp.Payment"}).data
        self.assertEqual(logs["count"], 2)
        # 9. notifications reached the student
        titles = {n["title"] for n in self.api(student_tok).get("/api/v1/notifications/", {"page_size": 50}).data["results"]}
        self.assertTrue({"Enrollment confirmed", "Payment received", "Your certificate is ready", "Application update"} <= titles)

    def test_idor_and_privilege_escalation_are_blocked(self):
        a, b = (User.objects.create_user(n, f"{n}@example.com", PW, role="student") for n in ("alice", "bob"))
        t = self.login("alice@example.com")
        c = self.api(t)
        for url in ("/api/v1/students/", "/api/v1/payments/", "/api/v1/enrollments/", "/api/v1/submissions/"):
            self.assertEqual(c.get(url).status_code, 200)   # allowed, but only own (empty) data
        for url in ("/api/v1/enquiries/", "/api/v1/audit-logs/", "/api/v1/reports/dashboard/", "/api/v1/reports/enrollments.xlsx"):
            self.assertEqual(c.get(url).status_code, 403, url)
        self.assertEqual(c.patch("/api/v1/auth/me/", {"role": "admin"}, format="json").status_code, 405)
        a.refresh_from_db()
        self.assertEqual(a.role, "student")
        # SQL-injection style input is treated as data
        self.assertEqual(self.api(self.login("alice@example.com")).get("/api/v1/students/", {"search": "' OR 1=1 --"}).status_code, 200)
