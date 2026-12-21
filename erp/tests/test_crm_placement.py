from datetime import date, timedelta

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.throttling import ScopedRateThrottle
from unittest.mock import patch

from erp.models import Company, Enquiry, JobApplication, JobPosting, Placement, Resume
from students.models import Student

from .base import ERPTestCase


class EnquiryTests(ERPTestCase):
    def test_public_enquiry_form_and_throttle(self):
        body = {"full_name": "Ravi <script>x</script>", "email": "ravi@example.com", "phone": "9000011111",
                "course_interest": self.course.id, "message": "Tell me more"}
        r = self.client.post(self.u("enquiry-public"), body, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        e = Enquiry.objects.get()
        self.assertEqual((e.full_name, e.source, e.status), ("Ravi x", "website", "new"))
        self.assertEqual(self.client.post(self.u("enquiry-public"), {"email": "bad"}, format="json").status_code, 400)
        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"enquiry": "2/hour"}):
            codes = [self.client.post(self.u("enquiry-public"), body, format="json").status_code for _ in range(3)]
        self.assertIn(429, codes)

    def test_crm_is_admin_only(self):
        Enquiry.objects.create(full_name="A", email="a@example.com", phone="1")
        self.assertEqual(self.client.get(self.u("enquiry-list")).status_code, 401)
        for u in (self.student.user, self.trainer.user):
            self.assertEqual(self.as_user(u).get(self.u("enquiry-list")).status_code, 403)
        self.assertEqual(self.as_user(self.admin).get(self.u("enquiry-list")).data["count"], 1)

    def test_pipeline_filters_and_search(self):
        for i, st in enumerate(["new", "contacted", "qualified", "lost"]):
            Enquiry.objects.create(full_name=f"Lead {i}", email=f"l{i}@example.com", phone="1", status=st)
        c = self.as_user(self.admin)
        self.assertEqual(c.get(self.u("enquiry-list"), {"status": "lost"}).data["count"], 1)
        self.assertEqual(c.get(self.u("enquiry-list"), {"search": "Lead 2"}).data["count"], 1)

    def test_convert_to_student_once(self):
        e = Enquiry.objects.create(full_name="Neha Shah", email="neha@example.com", phone="9000022222", status="qualified")
        c = self.as_user(self.admin)
        body = {"gender": "Female", "date_of_birth": "2002-02-02", "address": "Pune", "qualification": "BCA"}
        r = c.post(self.u("enquiry-convert", pk=e.pk), body, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        e.refresh_from_db()
        self.assertEqual(e.status, "converted")
        self.assertTrue(Student.objects.filter(email="neha@example.com").exists())
        self.assertEqual(c.post(self.u("enquiry-convert", pk=e.pk), body, format="json").status_code, 400)
        e2 = Enquiry.objects.create(full_name="Bad", email="b@example.com", phone="1")
        self.assertEqual(c.post(self.u("enquiry-convert", pk=e2.pk), dict(body, date_of_birth="2999-01-01"), format="json").status_code, 400)


class PlacementFlowTests(ERPTestCase):
    def setUp(self):
        super().setUp()
        self.company = Company.objects.create(name="Acme Tech", industry="IT")
        self.job = JobPosting.objects.create(company=self.company, title="Python Developer", salary_min=300000, salary_max=600000,
                                             deadline=date.today() + timedelta(days=10))

    def test_company_and_job_admin_crud_and_validation(self):
        c = self.as_user(self.admin)
        r = c.post(self.u("company-list"), {"name": "Globex"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(c.post(self.u("company-list"), {"name": "Globex"}, format="json").status_code, 400)
        body = {"company": r.data["id"], "title": "QA", "salary_min": "500", "salary_max": "100"}
        self.assertEqual(c.post(self.u("job-list"), body, format="json").status_code, 400)
        self.assertEqual(c.post(self.u("job-list"), dict(body, salary_max="900"), format="json").status_code, 201)
        self.assertEqual(self.as_user(self.student.user).post(self.u("company-list"), {"name": "X"}, format="json").status_code, 403)

    def test_students_only_see_open_unexpired_jobs(self):
        JobPosting.objects.create(company=self.company, title="Closed", status="closed")
        JobPosting.objects.create(company=self.company, title="Expired", deadline=date.today() - timedelta(days=1))
        titles = [j["title"] for j in self.results(self.as_user(self.student.user).get(self.u("job-list")))]
        self.assertEqual(titles, ["Python Developer"])
        self.assertEqual(self.as_user(self.admin).get(self.u("job-list")).data["count"], 3)

    def test_application_lifecycle_creates_placement(self):
        c = self.as_user(self.student.user)
        r = c.post(self.u("application-list"), {"job": self.job.id}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        app_id = r.data["id"]
        self.assertEqual(c.post(self.u("application-list"), {"job": self.job.id}, format="json").status_code, 400)
        # students cannot change status
        self.assertEqual(c.post(self.u("application-set-status", pk=app_id), {"status": "selected"}, format="json").status_code, 403)
        a = self.as_user(self.admin)
        self.assertEqual(a.post(self.u("application-set-status", pk=app_id), {"status": "interview"}, format="json").status_code, 400)
        when = (date.today() + timedelta(days=2)).isoformat() + "T10:00:00Z"
        self.assertEqual(a.post(self.u("application-set-status", pk=app_id), {"status": "interview", "interview_at": when}, format="json").status_code, 200)
        self.assertEqual(Placement.objects.count(), 0)
        self.assertEqual(a.post(self.u("application-set-status", pk=app_id), {"status": "selected"}, format="json").status_code, 200)
        self.assertEqual(Placement.objects.get().student_id, self.student.id)
        # idempotent: re-saving selected does not duplicate
        a.post(self.u("application-set-status", pk=app_id), {"status": "selected", "remarks": "ok"}, format="json")
        self.assertEqual(Placement.objects.count(), 1)
        self.assertTrue(any("selected" in m.body.lower() for m in mail.outbox))
        self.assertEqual(len(self.results(self.as_user(self.student.user).get(self.u("placement-list")))), 1)
        self.assertEqual(len(self.results(self.as_user(self.student2.user).get(self.u("placement-list")))), 0)
        self.assertEqual(self.as_user(self.student.user).post(self.u("application-withdraw", pk=app_id)).status_code, 400)

    def test_cannot_apply_to_closed_or_with_foreign_resume(self):
        self.job.status = "closed"
        self.job.save()
        c = self.as_user(self.student.user)
        # closed jobs are invisible to students -> serializer rejects the pk
        self.assertEqual(c.post(self.u("application-list"), {"job": self.job.id}, format="json").status_code, 400)
        self.job.status = "open"
        self.job.save()
        foreign = Resume.objects.create(student=self.student2, title="x", file=SimpleUploadedFile("a.pdf", b"%PDF"))
        r = c.post(self.u("application-list"), {"job": self.job.id, "resume": foreign.id}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(JobApplication.objects.count(), 0)

    def test_withdraw(self):
        app = JobApplication.objects.create(job=self.job, student=self.student)
        r = self.as_user(self.student.user).post(self.u("application-withdraw", pk=app.pk))
        self.assertEqual(r.data["status"], "withdrawn")
        other = JobApplication.objects.create(job=self.job, student=self.student2)
        self.assertEqual(self.as_user(self.student.user).post(self.u("application-withdraw", pk=other.pk)).status_code, 404)


class ResumeTests(ERPTestCase):
    def upload(self, user, name="cv.pdf", data=b"%PDF-1.4", **extra):
        f = SimpleUploadedFile(name, data, content_type="application/pdf")
        return self.as_user(user).post(self.u("resume-list"), {"title": "My CV", "file": f, **extra}, format="multipart")

    def test_student_uploads_own_resume_and_primary_switches(self):
        r1 = self.upload(self.student.user, is_primary="true")
        self.assertEqual(r1.status_code, 201, r1.data)
        self.assertEqual(r1.data["student"], self.student.id)
        r2 = self.upload(self.student.user, name="cv2.pdf", is_primary="true")
        self.assertEqual(Resume.objects.filter(student=self.student, is_primary=True).count(), 1)
        self.assertTrue(Resume.objects.get(pk=r2.data["id"]).is_primary)

    def test_validation_and_privacy(self):
        self.assertEqual(self.upload(self.student.user, name="cv.exe").status_code, 400)
        self.assertEqual(self.upload(self.student.user, data=b"0" * (5 * 1024 * 1024 + 1)).status_code, 400)
        self.upload(self.student.user)
        self.assertEqual(len(self.results(self.as_user(self.student2.user).get(self.u("resume-list")))), 0)
        self.assertEqual(len(self.results(self.as_user(self.admin).get(self.u("resume-list")))), 1)
        self.assertEqual(self.upload(self.admin).status_code, 400)  # admin must name a student
        self.assertEqual(self.upload(self.trainer.user).status_code, 403)

    def test_delete_is_soft(self):
        rid = self.upload(self.student.user).data["id"]
        self.assertEqual(self.as_user(self.student.user).delete(self.u("resume-detail", pk=rid)).status_code, 204)
        self.assertEqual(Resume.objects.count(), 0)
        self.assertEqual(Resume.all_objects.count(), 1)
