from datetime import date
from io import BytesIO
from unittest.mock import patch

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import load_workbook
from PIL import Image

from core.models import AuditLog, Notification
from erp.models import Certificate, Enquiry, Payment, ProfilePhoto
from erp.tasks import generate_certificate_pdf, generate_daily_report, send_fee_due_reminders

from .base import ERPTestCase, User


class CertificateTests(ERPTestCase):
    def setUp(self):
        super().setUp()
        self.done = self.enroll(self.student, self.course, "completed", 100)
        self.running = self.enroll(self.student2, self.course, "enrolled", 30)

    def test_issue_generates_pdf_and_notifies(self):
        r = self.as_user(self.trainer.user).post(self.u("certificate-issue"), {"enrollment": self.done.id}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        cert = Certificate.objects.get()
        self.assertTrue(cert.file.name.endswith(".pdf"))
        with cert.file.open("rb") as fh:
            self.assertTrue(fh.read(5) == b"%PDF-")
        self.assertTrue(r.data["file"])
        self.assertEqual(self.student.user.notifications.filter(title="Your certificate is ready").count(), 1)
        self.assertTrue(any("certificate" in m.subject.lower() for m in mail.outbox))

    def test_issue_is_idempotent(self):
        c = self.as_user(self.admin)
        a = c.post(self.u("certificate-issue"), {"enrollment": self.done.id}, format="json")
        b = c.post(self.u("certificate-issue"), {"enrollment": self.done.id}, format="json")
        self.assertEqual((a.status_code, b.status_code), (201, 200))
        self.assertEqual(a.data["certificate_no"], b.data["certificate_no"])
        self.assertEqual(Certificate.objects.count(), 1)

    def test_rules(self):
        self.assertEqual(self.as_user(self.admin).post(self.u("certificate-issue"), {"enrollment": self.running.id}, format="json").status_code, 400)
        self.assertEqual(self.as_user(self.trainer2.user).post(self.u("certificate-issue"), {"enrollment": self.done.id}, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.student.user).post(self.u("certificate-issue"), {"enrollment": self.done.id}, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.admin).post(self.u("certificate-issue"), {"enrollment": 9999}, format="json").status_code, 400)

    def test_public_verification_leaks_minimal_data(self):
        self.as_user(self.admin).post(self.u("certificate-issue"), {"enrollment": self.done.id}, format="json")
        cert = Certificate.objects.get()
        self.client.force_authenticate(None)
        ok = self.client.get(self.u("certificate-verify"), {"number": cert.certificate_no})
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.data["valid"])
        self.assertNotIn("email", str(ok.data))
        self.assertEqual(self.client.get(self.u("certificate-verify"), {"number": "SS-0000-FAKE"}).status_code, 404)
        self.assertEqual(self.client.get(self.u("certificate-verify")).status_code, 404)

    def test_student_lists_only_own_certificates(self):
        self.as_user(self.admin).post(self.u("certificate-issue"), {"enrollment": self.done.id}, format="json")
        self.assertEqual(len(self.results(self.as_user(self.student.user).get(self.u("certificate-list")))), 1)
        self.assertEqual(len(self.results(self.as_user(self.student2.user).get(self.u("certificate-list")))), 0)
        self.assertEqual(len(self.results(self.as_user(self.trainer2.user).get(self.u("certificate-list")))), 0)

    def test_task_handles_missing_certificate(self):
        self.assertIsNone(generate_certificate_pdf(99999))


class ReportTests(ERPTestCase):
    def setUp(self):
        super().setUp()
        self.enroll(self.student, self.course)
        Payment.objects.create(student=self.student, course=self.course, amount="3000")
        Payment.objects.create(student=self.student, course=self.course, amount="999", status="failed")
        Enquiry.objects.create(full_name="L", email="l@example.com", phone="1")

    def test_dashboard_stats_admin_only(self):
        r = self.as_user(self.admin).get(self.u("report_dashboard"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["revenue_total"], "3000.00")
        self.assertEqual(r.data["students"], 2)
        self.assertEqual(r.data["open_enquiries"], 1)
        self.assertEqual(r.data["top_courses"][0]["course"], "Python Full Stack")
        for u in (self.student.user, self.trainer.user):
            self.assertEqual(self.as_user(u).get(self.u("report_dashboard")).status_code, 403)

    def test_dashboard_cache_is_used_and_invalidated(self):
        c = self.as_user(self.admin)
        c.get(self.u("report_dashboard"))
        with patch("erp.reports._build_dashboard", side_effect=AssertionError("should be cached")):
            self.assertEqual(c.get(self.u("report_dashboard")).status_code, 200)
        Payment.objects.create(student=self.student, course=self.course, amount="1000")
        self.assertEqual(c.get(self.u("report_dashboard")).data["revenue_total"], "4000.00")

    def test_revenue_report(self):
        rows = self.as_user(self.admin).get(self.u("report_revenue")).data
        self.assertEqual(rows[0]["total"], "3000.00")
        self.assertEqual(rows[0]["payments"], 1)

    def test_excel_export_and_formula_injection_guard(self):
        self.student.full_name = "=HYPERLINK(\"http://evil\")"
        self.student.save()
        r = self.as_user(self.admin).get(self.u("report_enrollments_xlsx"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Enrollments", "Revenue"])
        cell = wb["Enrollments"]["B2"].value
        self.assertTrue(cell.startswith("'="))
        self.assertEqual(self.as_user(self.student.user).get(self.u("report_enrollments_xlsx")).status_code, 403)


class TaskTests(ERPTestCase):
    def test_fee_reminders(self):
        self.enroll(self.student, self.course)
        self.enroll(self.student2, self.course2)
        Payment.objects.create(student=self.student2, course=self.course2, amount="5000")  # fully paid
        self.assertEqual(send_fee_due_reminders(), 1)
        self.assertTrue(Notification.objects.filter(user=self.student.user, title="Fee reminder").exists())
        self.assertFalse(Notification.objects.filter(user=self.student2.user, title="Fee reminder").exists())

    def test_daily_report_emails_superusers(self):
        User.objects.create_superuser("root", "root@example.com", "S3cure!LongPass2026")
        stats = generate_daily_report()
        self.assertIn("students", stats)
        self.assertEqual(mail.outbox[-1].to, ["root@example.com"])


class NotificationApiTests(ERPTestCase):
    def test_user_sees_and_marks_only_own(self):
        n1 = Notification.objects.create(user=self.student.user, title="a")
        Notification.objects.create(user=self.student.user, title="b")
        other = Notification.objects.create(user=self.student2.user, title="c")
        c = self.as_user(self.student.user)
        self.assertEqual(c.get(self.u("notification-list")).data["count"], 2)
        self.assertEqual(c.get(self.u("notification-list"), {"is_read": "false"}).data["count"], 2)
        self.assertTrue(c.post(self.u("notification-mark-read", pk=n1.pk)).data["is_read"])
        self.assertEqual(c.post(self.u("notification-mark-read", pk=other.pk)).status_code, 404)
        self.assertEqual(c.post(self.u("notification-mark-all-read")).data["updated"], 1)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.u("notification-list")).status_code, 401)


class AuditApiTests(ERPTestCase):
    def test_changes_are_audited_with_acting_user(self):
        c = self.as_user(self.admin)
        r = c.post(self.u("company-list"), {"name": "Initech"}, format="json")
        c.patch(self.u("company-detail", pk=r.data["id"]), {"industry": "Software"}, format="json")
        c.delete(self.u("company-detail", pk=r.data["id"]))
        logs = list(AuditLog.objects.filter(model_label="erp.Company").order_by("id"))
        self.assertEqual([l.action for l in logs], ["create", "update", "delete"])
        self.assertTrue(all(l.user_id == self.admin.id for l in logs))
        self.assertEqual(logs[1].changes["industry"], ["", "Software"])
        self.assertTrue(all(l.request_id for l in logs))

    def test_audit_endpoint_is_admin_only(self):
        self.as_user(self.admin).post(self.u("company-list"), {"name": "Initech"}, format="json")
        self.assertEqual(self.as_user(self.admin).get(self.u("audit-log-list"), {"model_label": "erp.Company"}).data["count"], 1)
        self.assertEqual(self.as_user(self.trainer.user).get(self.u("audit-log-list")).status_code, 403)
        self.assertEqual(self.as_user(self.student.user).get(self.u("audit-log-list")).status_code, 403)


class PhotoTests(ERPTestCase):
    def png(self, size=(1200, 800)):
        buf = BytesIO()
        Image.new("RGB", size, (200, 30, 30)).save(buf, "PNG")
        return SimpleUploadedFile("me.png", buf.getvalue(), content_type="image/png")

    def test_upload_resizes_and_replaces(self):
        c = self.as_user(self.student.user)
        self.assertEqual(c.get(self.u("v1_photo")).status_code, 404)
        r = c.put(self.u("v1_photo"), {"image": self.png()}, format="multipart")
        self.assertEqual(r.status_code, 200, r.data)
        photo = ProfilePhoto.objects.get(user=self.student.user)
        with Image.open(photo.image.path) as img:
            self.assertLessEqual(max(img.size), 512)
            self.assertEqual(img.size, (512, 341))
        first = photo.image.name
        c.put(self.u("v1_photo"), {"image": self.png((100, 100))}, format="multipart")
        self.assertEqual(ProfilePhoto.objects.count(), 1)
        self.assertEqual(c.get(self.u("v1_me")).data["photo"], ProfilePhoto.objects.get().image.url)
        self.assertEqual(c.delete(self.u("v1_photo")).status_code, 204)
        self.assertEqual(ProfilePhoto.objects.count(), 0)

    def test_rejects_non_images(self):
        c = self.as_user(self.student.user)
        fake = SimpleUploadedFile("evil.png", b"not an image at all", content_type="image/png")
        self.assertEqual(c.put(self.u("v1_photo"), {"image": fake}, format="multipart").status_code, 400)
        script = SimpleUploadedFile("evil.php", b"<?php ?>", content_type="image/png")
        self.assertEqual(c.put(self.u("v1_photo"), {"image": script}, format="multipart").status_code, 400)
