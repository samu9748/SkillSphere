from datetime import date, timedelta

from erp.models import Attendance, Batch, Payment

from .base import ERPTestCase


class BatchApiTests(ERPTestCase):
    def batch_payload(self, **kw):
        p = {"code": "B-2026-01", "name": "Morning", "course": self.course.id, "trainer": self.trainer.id,
             "start_date": "2026-01-05", "end_date": "2026-06-30", "capacity": 2, "schedule": "Mon-Fri 10:00", "status": "running"}
        p.update(kw)
        return p

    def make_batch(self, **kw):
        defaults = dict(code="B1", name="Batch 1", course=self.course, trainer=self.trainer,
                        start_date=date.today() - timedelta(days=10), end_date=date.today() + timedelta(days=60),
                        capacity=2, status="running")
        defaults.update(kw)
        return Batch.objects.create(**defaults)

    def test_admin_creates_batch_with_validation(self):
        c = self.as_user(self.admin)
        self.assertEqual(c.post(self.u("batch-list"), self.batch_payload(), format="json").status_code, 201)
        self.assertEqual(c.post(self.u("batch-list"), self.batch_payload(), format="json").status_code, 400)  # dup code
        r = c.post(self.u("batch-list"), self.batch_payload(code="X", end_date="2025-01-01"), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("end_date", r.data)
        self.assertEqual(c.post(self.u("batch-list"), self.batch_payload(code="Y", capacity=0), format="json").status_code, 400)

    def test_soft_delete_frees_code_and_hides_row(self):
        c = self.as_user(self.admin)
        pk = c.post(self.u("batch-list"), self.batch_payload(), format="json").data["id"]
        self.assertEqual(c.delete(self.u("batch-detail", pk=pk)).status_code, 204)
        self.assertEqual(c.get(self.u("batch-detail", pk=pk)).status_code, 404)
        self.assertTrue(Batch.all_objects.get(pk=pk).is_deleted)
        self.assertEqual(c.post(self.u("batch-list"), self.batch_payload(), format="json").status_code, 201)

    def test_add_students_rules(self):
        b = self.make_batch()
        c = self.as_user(self.admin)
        url = self.u("batch-add-students", pk=b.pk)
        # not enrolled -> rejected
        self.assertEqual(c.post(url, {"student_ids": [self.student.id]}, format="json").status_code, 400)
        self.enroll(self.student, self.course)
        self.enroll(self.student2, self.course)
        self.assertEqual(c.post(url, {"student_ids": [self.student.id]}, format="json").status_code, 200)
        self.assertEqual(c.post(url, {"student_ids": [self.student.id, self.student2.id]}, format="json").status_code, 200)
        b.capacity = 1
        b.save()
        r = c.post(url, {"student_ids": [self.student.id, self.student2.id]}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("capacity", str(r.data))
        self.assertEqual(c.post(url, {"student_ids": [99999]}, format="json").status_code, 400)
        r = c.post(self.u("batch-remove-students", pk=b.pk), {"student_ids": [self.student.id]}, format="json")
        self.assertEqual(r.data["student_count"], 1)

    def test_role_visibility(self):
        b = self.make_batch()
        self.make_batch(code="B2", trainer=self.trainer2)
        b.students.add(self.student)
        self.assertEqual(len(self.results(self.as_user(self.trainer.user).get(self.u("batch-list")))), 1)
        self.assertEqual(len(self.results(self.as_user(self.student.user).get(self.u("batch-list")))), 1)
        self.assertEqual(len(self.results(self.as_user(self.student2.user).get(self.u("batch-list")))), 0)
        self.assertEqual(self.as_user(self.trainer.user).post(self.u("batch-list"), self.batch_payload(), format="json").status_code, 403)


class AttendanceApiTests(ERPTestCase):
    def setUp(self):
        super().setUp()
        self.batch = Batch.objects.create(
            code="B1", name="Batch 1", course=self.course, trainer=self.trainer,
            start_date=date.today() - timedelta(days=10), end_date=date.today() + timedelta(days=60), status="running")
        self.batch.students.add(self.student, self.student2)
        self.other_batch = Batch.objects.create(
            code="B2", name="Batch 2", course=self.course2, trainer=self.trainer2,
            start_date=date.today(), end_date=date.today() + timedelta(days=60), status="running")

    def test_trainer_marks_attendance_for_own_batch(self):
        c = self.as_user(self.trainer.user)
        p = {"batch": self.batch.id, "student": self.student.id, "date": str(date.today()), "status": "present"}
        r = c.post(self.u("attendance-list"), p, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["marked_by"], self.trainer.user.id)
        self.assertEqual(c.post(self.u("attendance-list"), p, format="json").status_code, 400)  # duplicate

    def test_rules_future_date_nonmember_and_foreign_batch(self):
        c = self.as_user(self.trainer.user)
        future = str(date.today() + timedelta(days=1))
        self.assertEqual(c.post(self.u("attendance-list"), {"batch": self.batch.id, "student": self.student.id, "date": future, "status": "present"}, format="json").status_code, 400)
        self.batch.students.remove(self.student2)
        self.assertEqual(c.post(self.u("attendance-list"), {"batch": self.batch.id, "student": self.student2.id, "status": "present"}, format="json").status_code, 400)
        self.other_batch.students.add(self.student)
        self.assertEqual(c.post(self.u("attendance-list"), {"batch": self.other_batch.id, "student": self.student.id, "status": "present"}, format="json").status_code, 403)

    def test_bulk_marking_is_idempotent_and_validated(self):
        c = self.as_user(self.trainer.user)
        body = {"batch": self.batch.id, "date": str(date.today()), "records": [
            {"student": self.student.id, "status": "present"}, {"student": self.student2.id, "status": "absent", "remarks": "sick"}]}
        self.assertEqual(c.post(self.u("attendance-bulk"), body, format="json").data["marked"], 2)
        body["records"][1]["status"] = "late"
        self.assertEqual(c.post(self.u("attendance-bulk"), body, format="json").status_code, 200)
        self.assertEqual(Attendance.objects.count(), 2)
        self.assertEqual(Attendance.objects.get(student=self.student2).status, "late")
        bad = dict(body, records=[{"student": self.student.id, "status": "weird"}])
        self.assertEqual(c.post(self.u("attendance-bulk"), bad, format="json").status_code, 400)
        self.assertEqual(c.post(self.u("attendance-bulk"), dict(body, records=[]), format="json").status_code, 400)
        foreign = self.as_user(self.trainer2.user).post(self.u("attendance-bulk"), body, format="json")
        self.assertEqual(foreign.status_code, 403)
        self.assertEqual(self.as_user(self.student.user).post(self.u("attendance-bulk"), body, format="json").status_code, 403)

    def test_summary_percentages_and_student_scope(self):
        for i, st in enumerate(["present", "late", "absent", "present"]):
            Attendance.objects.create(batch=self.batch, student=self.student, date=date.today() - timedelta(days=i), status=st)
        Attendance.objects.create(batch=self.batch, student=self.student2, date=date.today(), status="absent")
        rows = self.as_user(self.trainer.user).get(self.u("attendance-summary"), {"batch": self.batch.id}).data
        by = {r["student"]: r for r in rows}
        self.assertEqual(by[self.student.id]["percentage"], 75.0)
        self.assertEqual(by[self.student2.id]["percentage"], 0.0)
        mine = self.as_user(self.student.user).get(self.u("attendance-summary")).data
        self.assertEqual([r["student"] for r in mine], [self.student.id])
        self.assertEqual(self.as_user(self.trainer.user).get(self.u("attendance-summary"), {"batch": "x"}).status_code, 400)

    def test_student_cannot_write_or_see_others(self):
        a = Attendance.objects.create(batch=self.batch, student=self.student2, date=date.today())
        c = self.as_user(self.student.user)
        self.assertEqual(self.results(c.get(self.u("attendance-list"))), [])
        self.assertEqual(c.patch(self.u("attendance-detail", pk=a.pk), {"status": "absent"}, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.trainer.user).delete(self.u("attendance-detail", pk=a.pk)).status_code, 403)
        self.assertEqual(self.as_user(self.admin).delete(self.u("attendance-detail", pk=a.pk)).status_code, 204)


class PaymentApiTests(ERPTestCase):
    def setUp(self):
        super().setUp()
        self.enroll(self.student, self.course)

    def pay(self, amount, **kw):
        body = {"student": self.student.id, "course": self.course.id, "amount": amount, "method": "upi"}
        body.update(kw)
        return self.as_user(self.admin).post(self.u("payment-list"), body, format="json")

    def test_record_payment_receipt_and_notification(self):
        r = self.pay("2500.50")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data["receipt_no"].startswith("RCPT-"))
        self.assertEqual(self.student.user.notifications.filter(title="Payment received").count(), 1)

    def test_validation(self):
        self.assertEqual(self.pay("0").status_code, 400)
        self.assertEqual(self.pay("-5").status_code, 400)
        self.assertEqual(self.pay("100", course=self.course2.id).status_code, 400)  # not enrolled
        self.assertEqual(self.pay("100", method="bitcoin").status_code, 400)

    def test_fee_summary_counts_only_completed(self):
        self.pay("4000")
        self.pay("1000", status="pending")
        self.pay("500", status="failed")
        r = self.as_user(self.admin).get(self.u("payment-summary"), {"student": self.student.id})
        row = r.data["courses"][0]
        self.assertEqual((row["fees"], row["paid"], row["due"]), ("10000.00", "4000.00", "6000.00"))
        mine = self.as_user(self.student.user).get(self.u("payment-summary")).data
        self.assertEqual(mine["courses"][0]["due"], "6000.00")
        self.assertEqual(self.as_user(self.admin).get(self.u("payment-summary")).status_code, 400)

    def test_overpayment_never_gives_negative_due(self):
        self.pay("10000")
        self.pay("500")
        due = self.as_user(self.student.user).get(self.u("payment-summary")).data["courses"][0]["due"]
        self.assertEqual(due, "0.00")

    def test_permissions_and_scoping(self):
        self.pay("100")
        Payment.objects.create(student=self.student2, course=self.course, amount="50")
        self.assertEqual(len(self.results(self.as_user(self.student.user).get(self.u("payment-list")))), 1)
        self.assertEqual(self.as_user(self.trainer.user).get(self.u("payment-list")).status_code, 403)
        self.assertEqual(self.as_user(self.student.user).post(self.u("payment-list"), {}, format="json").status_code, 403)

    def test_deleting_a_payment_is_soft(self):
        pk = self.pay("100").data["id"]
        self.as_user(self.admin).delete(self.u("payment-detail", pk=pk))
        self.assertEqual(Payment.objects.count(), 0)
        self.assertEqual(Payment.all_objects.count(), 1)
