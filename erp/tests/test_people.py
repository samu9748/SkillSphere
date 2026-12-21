from datetime import date

from courses.models import Enrollment
from students.models import Student

from .base import ERPTestCase, make_student


class StudentApiTests(ERPTestCase):
    def payload(self, **kw):
        base = {"student_id": "ST777", "full_name": "Asha Rao", "email": "asha@example.com", "phone": "9000000001",
                "gender": "Female", "date_of_birth": "2001-05-05", "address": "Pune", "enrollment_date": "2026-01-01",
                "qualification": "BSc"}
        base.update(kw)
        return base

    def test_admin_crud(self):
        c = self.as_user(self.admin)
        r = c.post(self.u("student-list"), self.payload(), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        pk = r.data["id"]
        self.assertEqual(c.patch(self.u("student-detail", pk=pk), {"phone": "9111111111"}, format="json").data["phone"], "9111111111")
        self.assertEqual(c.delete(self.u("student-detail", pk=pk)).status_code, 204)

    def test_html_is_stripped_from_input(self):
        c = self.as_user(self.admin)
        r = c.post(self.u("student-list"), self.payload(full_name="<script>alert(1)</script>Asha <b>Rao</b>"), format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["full_name"], "alert(1)Asha Rao")

    def test_duplicate_email_rejected(self):
        c = self.as_user(self.admin)
        r = c.post(self.u("student-list"), self.payload(email="student1@example.com"), format="json")
        self.assertEqual(r.status_code, 400)

    def test_pagination_search_filter_ordering(self):
        for i in range(12):
            make_student(f"bulk{i:02d}", with_user=False)
        c = self.as_user(self.admin)
        r = c.get(self.u("student-list"), {"page_size": 5})
        self.assertEqual(r.data["count"], 14)
        self.assertEqual(len(r.data["results"]), 5)
        self.assertIsNotNone(r.data["next"])
        r = c.get(self.u("student-list"), {"search": "bulk03"})
        self.assertEqual(r.data["count"], 1)
        r = c.get(self.u("student-list"), {"ordering": "-full_name", "page_size": 2})
        names = [x["full_name"] for x in r.data["results"]]
        self.assertEqual(names, sorted(names, reverse=True))
        self.assertEqual(c.get(self.u("student-list"), {"page_size": 1000}).data["results"].__len__(), 14)
        self.assertEqual(c.get(self.u("student-list"), {"is_active": "false"}).data["count"], 0)

    def test_role_scoping(self):
        self.enroll(self.student, self.course)
        self.assertEqual(len(self.results(self.as_user(self.student.user).get(self.u("student-list")))), 1)
        ids = [x["id"] for x in self.results(self.as_user(self.trainer.user).get(self.u("student-list")))]
        self.assertEqual(ids, [self.student.id])
        self.assertEqual(self.results(self.as_user(self.trainer2.user).get(self.u("student-list"))), [])
        # students cannot write
        self.assertEqual(self.as_user(self.student.user).post(self.u("student-list"), self.payload(), format="json").status_code, 403)

    def test_student_me_endpoint(self):
        c = self.as_user(self.student.user)
        self.assertEqual(c.get(self.u("student-me")).data["student_id"], self.student.student_id)
        r = c.patch(self.u("student-me"), {"phone": "9123456789", "email": "hack@example.com"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.student.refresh_from_db()
        self.student.user.refresh_from_db()
        self.assertEqual(self.student.phone, "9123456789")
        self.assertEqual(self.student.user.phone, "9123456789")
        self.assertEqual(self.student.email, "student1@example.com")  # read-only
        self.assertEqual(self.as_user(self.trainer.user).get(self.u("student-me")).status_code, 403)


class EnrollmentApiTests(ERPTestCase):
    def test_student_enrolls_once_and_can_reenroll_after_cancel(self):
        c = self.as_user(self.student.user)
        r = c.post(self.u("enrollment-list"), {"course": self.course.id}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["student"], self.student.id)
        self.assertEqual(c.post(self.u("enrollment-list"), {"course": self.course.id}, format="json").status_code, 400)
        pk = r.data["id"]
        self.assertEqual(c.post(self.u("enrollment-cancel", pk=pk)).data["status"], "cancelled")
        r2 = c.post(self.u("enrollment-list"), {"course": self.course.id}, format="json")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.data["status"], "enrolled")
        self.assertEqual(Enrollment.objects.count(), 1)

    def test_inactive_course_rejected(self):
        self.course.status = "inactive"
        self.course.save()
        r = self.as_user(self.student.user).post(self.u("enrollment-list"), {"course": self.course.id}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_admin_must_supply_student(self):
        c = self.as_user(self.admin)
        self.assertEqual(c.post(self.u("enrollment-list"), {"course": self.course.id}, format="json").status_code, 400)
        r = c.post(self.u("enrollment-list"), {"course": self.course.id, "student": self.student.id}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_trainer_progress_only_on_own_courses(self):
        e = self.enroll(self.student, self.course)
        e2 = self.enroll(self.student, self.course2)
        c = self.as_user(self.trainer.user)
        r = c.post(self.u("enrollment-progress", pk=e.pk), {"progress": 100}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status"], "completed")
        self.assertEqual(c.post(self.u("enrollment-progress", pk=e.pk), {"progress": 150}, format="json").status_code, 400)
        self.assertEqual(c.post(self.u("enrollment-progress", pk=e2.pk), {"progress": 10}, format="json").status_code, 404)
        self.assertEqual(self.as_user(self.student.user).post(self.u("enrollment-progress", pk=e.pk), {"progress": 5}, format="json").status_code, 403)

    def test_completed_cannot_be_cancelled_and_student_sees_only_own(self):
        e = self.enroll(self.student, self.course, "completed", 100)
        self.enroll(self.student2, self.course)
        c = self.as_user(self.student.user)
        self.assertEqual(c.post(self.u("enrollment-cancel", pk=e.pk)).status_code, 400)
        self.assertEqual(len(self.results(c.get(self.u("enrollment-list")))), 1)

    def test_enrollment_creates_notifications(self):
        self.as_user(self.student.user).post(self.u("enrollment-list"), {"course": self.course.id}, format="json")
        self.assertEqual(self.student.user.notifications.count(), 1)
        self.assertEqual(self.trainer.user.notifications.count(), 1)


class TrainerApiTests(ERPTestCase):
    def test_trainer_list_visibility(self):
        self.trainer2.is_active = False
        self.trainer2.save()
        self.assertEqual(len(self.results(self.as_user(self.student.user).get(self.u("trainer-list")))), 1)
        self.assertEqual(len(self.results(self.as_user(self.admin).get(self.u("trainer-list")))), 2)
        self.assertEqual(self.as_user(self.trainer.user).delete(self.u("trainer-detail", pk=self.trainer2.pk)).status_code, 403)
