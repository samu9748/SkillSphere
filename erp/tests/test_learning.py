from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from erp.models import Assignment, Exam, ExamResult, Submission, grade_for

from .base import ERPTestCase


class AssignmentSubmissionTests(ERPTestCase):
    def setUp(self):
        super().setUp()
        self.enroll(self.student, self.course)
        self.assignment = Assignment.objects.create(
            course=self.course, title="Build a CRUD app", due_date=timezone.now() + timedelta(days=3), max_marks=50)

    def test_trainer_creates_assignment_only_for_own_course(self):
        body = {"course": self.course.id, "title": "A1", "due_date": (timezone.now() + timedelta(days=1)).isoformat(), "max_marks": 20}
        r = self.as_user(self.trainer.user).post(self.u("assignment-list"), body, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["created_by"], self.trainer.user.id)
        self.assertEqual(self.as_user(self.trainer2.user).post(self.u("assignment-list"), body, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.student.user).post(self.u("assignment-list"), body, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.trainer.user).post(self.u("assignment-list"), dict(body, max_marks=0), format="json").status_code, 400)

    def test_student_sees_only_enrolled_course_assignments(self):
        Assignment.objects.create(course=self.course2, title="Other", due_date=timezone.now())
        titles = [a["title"] for a in self.results(self.as_user(self.student.user).get(self.u("assignment-list")))]
        self.assertEqual(titles, ["Build a CRUD app"])
        self.assertEqual(len(self.results(self.as_user(self.student2.user).get(self.u("assignment-list")))), 0)

    def test_submission_text_and_file_flow_with_grading(self):
        c = self.as_user(self.student.user)
        f = SimpleUploadedFile("solution.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        r = c.post(self.u("submission-list"), {"assignment": self.assignment.id, "text": "done", "file": f}, format="multipart")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertFalse(r.data["is_late"])
        sub_id = r.data["id"]
        # duplicates rejected
        self.assertEqual(c.post(self.u("submission-list"), {"assignment": self.assignment.id, "text": "again"}, format="json").status_code, 400)
        # edit allowed before grading
        self.assertEqual(c.patch(self.u("submission-detail", pk=sub_id), {"text": "improved"}, format="json").status_code, 200)
        # student cannot grade; wrong trainer cannot see; right trainer grades
        self.assertEqual(c.post(self.u("submission-grade", pk=sub_id), {"marks": 40}, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.trainer2.user).post(self.u("submission-grade", pk=sub_id), {"marks": 40}, format="json").status_code, 404)
        t = self.as_user(self.trainer.user)
        self.assertEqual(t.post(self.u("submission-grade", pk=sub_id), {"marks": 51}, format="json").status_code, 400)
        g = t.post(self.u("submission-grade", pk=sub_id), {"marks": 45, "feedback": "<b>Great</b> work"}, format="json")
        self.assertEqual(g.status_code, 200)
        self.assertEqual((g.data["marks"], g.data["status"]), (45, "graded"))
        self.assertEqual(self.student.user.notifications.filter(title="Assignment graded").count(), 1)
        # no edits after grading
        c = self.as_user(self.student.user)
        self.assertEqual(c.patch(self.u("submission-detail", pk=sub_id), {"text": "late edit"}, format="json").status_code, 400)

    def test_upload_validation(self):
        c = self.as_user(self.student.user)
        bad_ext = SimpleUploadedFile("run.exe", b"MZ", content_type="application/octet-stream")
        r = c.post(self.u("submission-list"), {"assignment": self.assignment.id, "file": bad_ext}, format="multipart")
        self.assertEqual(r.status_code, 400)
        big = SimpleUploadedFile("big.pdf", b"0" * (5 * 1024 * 1024 + 1), content_type="application/pdf")
        r = c.post(self.u("submission-list"), {"assignment": self.assignment.id, "file": big}, format="multipart")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(c.post(self.u("submission-list"), {"assignment": self.assignment.id}, format="json").status_code, 400)
        self.assertEqual(Submission.objects.count(), 0)

    def test_late_flag_and_enrollment_requirement(self):
        late = Assignment.objects.create(course=self.course, title="Late one", due_date=timezone.now() - timedelta(days=1))
        r = self.as_user(self.student.user).post(self.u("submission-list"), {"assignment": late.id, "text": "x"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.data["is_late"])
        r = self.as_user(self.student2.user).post(self.u("submission-list"), {"assignment": self.assignment.id, "text": "x"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_student_cannot_read_other_submissions(self):
        sub = Submission.objects.create(assignment=self.assignment, student=self.student, text="mine")
        self.enroll(self.student2, self.course)
        self.assertEqual(self.as_user(self.student2.user).get(self.u("submission-detail", pk=sub.pk)).status_code, 404)


class ExamTests(ERPTestCase):
    def setUp(self):
        super().setUp()
        self.enroll(self.student, self.course)
        self.exam = Exam.objects.create(course=self.course, title="Mid-term", exam_date="2026-03-01", total_marks=100, pass_marks=40)

    def test_grade_boundaries(self):
        self.assertEqual([grade_for(x) for x in (95, 90, 89.9, 80, 70, 60, 50, 49.99, 0)],
                         ["A+", "A+", "A", "A", "B", "C", "D", "F", "F"])

    def test_exam_creation_rules(self):
        t = self.as_user(self.trainer.user)
        body = {"course": self.course.id, "title": "Final", "exam_date": "2026-06-01", "total_marks": 100, "pass_marks": 35}
        self.assertEqual(t.post(self.u("exam-list"), body, format="json").status_code, 201)
        self.assertEqual(t.post(self.u("exam-list"), dict(body, pass_marks=150), format="json").status_code, 400)
        self.assertEqual(t.post(self.u("exam-list"), dict(body, total_marks=0), format="json").status_code, 400)
        self.assertEqual(self.as_user(self.trainer2.user).post(self.u("exam-list"), body, format="json").status_code, 403)

    def test_results_grade_pass_and_validation(self):
        t = self.as_user(self.trainer.user)
        r = t.post(self.u("exam-result-list"), {"exam": self.exam.id, "student": self.student.id, "marks_obtained": "85.50"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data["grade"], r.data["passed"]), ("A", True))
        self.assertEqual(t.post(self.u("exam-result-list"), {"exam": self.exam.id, "student": self.student.id, "marks_obtained": "10"}, format="json").status_code, 400)  # duplicate
        self.assertEqual(t.post(self.u("exam-result-list"), {"exam": self.exam.id, "student": self.student2.id, "marks_obtained": "10"}, format="json").status_code, 400)  # not enrolled
        self.enroll(self.student2, self.course)
        self.assertEqual(t.post(self.u("exam-result-list"), {"exam": self.exam.id, "student": self.student2.id, "marks_obtained": "101"}, format="json").status_code, 400)
        r = t.post(self.u("exam-result-list"), {"exam": self.exam.id, "student": self.student2.id, "marks_obtained": "39"}, format="json")
        self.assertEqual((r.data["grade"], r.data["passed"]), ("F", False))
        upd = t.patch(self.u("exam-result-detail", pk=r.data["id"]), {"marks_obtained": "40"}, format="json")
        self.assertEqual((upd.data["grade"], upd.data["passed"]), ("F", True))  # 40% = F grade but meets pass marks

    def test_student_sees_only_own_results(self):
        self.enroll(self.student2, self.course)
        ExamResult.objects.create(exam=self.exam, student=self.student, marks_obtained=70)
        ExamResult.objects.create(exam=self.exam, student=self.student2, marks_obtained=60)
        rows = self.results(self.as_user(self.student.user).get(self.u("exam-result-list")))
        self.assertEqual([r["student"] for r in rows], [self.student.id])
        self.assertEqual(self.as_user(self.student.user).patch(self.u("exam-result-detail", pk=rows[0]["id"]), {"marks_obtained": 100}, format="json").status_code, 403)
        self.assertEqual(len(self.results(self.as_user(self.trainer2.user).get(self.u("exam-result-list")))), 0)
