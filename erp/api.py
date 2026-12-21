"""Versioned REST API (``/api/v1/``): role-scoped ViewSets for the whole ERP."""
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from core.models import AuditLog, Notification
from core.notifications import notify
from core.pagination import StandardPagination
from core.permissions import RolePermission, effective_role, get_student, get_trainer
from courses.models import Enrollment
from students.models import Student
from trainers.models import Trainer

from . import models as m
from . import reports
from . import serializers as s
from .tasks import generate_certificate_pdf


# --------------------------------------------------------------------------
# Base classes & helpers
# --------------------------------------------------------------------------
class ScopedViewSet(viewsets.ModelViewSet):
    """ModelViewSet whose queryset is narrowed per role via ``scope_<role>``."""

    permission_classes = [IsAuthenticated, RolePermission]
    pagination_class = StandardPagination
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]

    def get_queryset(self):
        qs = super().get_queryset()
        role = effective_role(self.request.user)
        scoper = getattr(self, f"scope_{role}", None)
        return scoper(qs) if scoper else qs.none()

    def scope_admin(self, qs):
        return qs

    # -- profile helpers ---------------------------------------------------
    def my_student(self):
        student = get_student(self.request.user)
        if student is None:
            raise PermissionDenied("A student profile is required.")
        return student

    def my_trainer(self):
        trainer = get_trainer(self.request.user)
        if trainer is None:
            raise PermissionDenied("A trainer profile is required.")
        return trainer

    def require_trainer_owns_course(self, course):
        if effective_role(self.request.user) == "trainer" and course.trainer_id != self.my_trainer().id:
            raise PermissionDenied("You can only manage your own courses.")

    def enrolled_course_ids(self):
        return Enrollment.objects.filter(student__user=self.request.user).exclude(status="cancelled").values("course_id")


def _trainer_students(trainer):
    return Enrollment.objects.filter(course__trainer=trainer).exclude(status="cancelled").values("student_id")


# --------------------------------------------------------------------------
# People
# --------------------------------------------------------------------------
class StudentViewSet(ScopedViewSet):
    queryset = Student.objects.all()
    serializer_class = s.StudentSerializer
    read_roles = {"admin", "trainer", "student"}
    action_roles = {"me": {"student"}}
    search_fields = ["full_name", "email", "student_id", "phone"]
    ordering_fields = ["full_name", "student_id", "enrollment_date", "created_at"]
    filterset_fields = {"is_active": ["exact"], "gender": ["exact"], "enrollment_date": ["gte", "lte"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(id__in=_trainer_students(t)) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(user=self.request.user)

    @action(detail=False, methods=["get", "patch"])
    def me(self, request, **kwargs):
        student = self.my_student()
        if request.method == "GET":
            return Response(s.StudentSelfSerializer(student).data)
        ser = s.StudentSelfSerializer(student, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            ser.save()
            user = request.user
            user.first_name, user.phone = student.full_name, student.phone
            user.save(update_fields=["first_name", "phone"])
        return Response(ser.data)


class TrainerViewSet(ScopedViewSet):
    queryset = Trainer.objects.all()
    serializer_class = s.TrainerSerializer
    read_roles = {"admin", "trainer", "student"}
    search_fields = ["full_name", "email", "trainer_id", "specialization"]
    ordering_fields = ["full_name", "experience", "joining_date"]
    filterset_fields = {"is_active": ["exact"], "specialization": ["exact", "icontains"]}

    def scope_trainer(self, qs):
        return qs

    def scope_student(self, qs):
        return qs.filter(is_active=True)


class EnrollmentViewSet(ScopedViewSet):
    queryset = Enrollment.objects.select_related("student", "course")
    serializer_class = s.EnrollmentSerializer
    action_roles = {
        "create": {"admin", "student"}, "progress": {"admin", "trainer"},
        "cancel": {"admin", "student"},
    }
    search_fields = ["student__full_name", "course__course_name", "student__student_id"]
    ordering_fields = ["enrollment_date", "progress", "created_at"]
    filterset_fields = {"status": ["exact"], "course": ["exact"], "student": ["exact"], "progress": ["gte", "lte"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(course__trainer=t) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(student__user=self.request.user)

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        course = ser.validated_data["course"]
        if effective_role(request.user) == "student":
            student = self.my_student()
        else:
            student = ser.validated_data.get("student")
            if student is None:
                raise ValidationError({"student": "This field is required."})
        if course.status != "active":
            raise ValidationError({"course": "Only active courses accept enrollments."})
        enrollment, created = Enrollment.objects.get_or_create(student=student, course=course)
        if not created:
            if enrollment.status != "cancelled":
                raise ValidationError("Already enrolled in this course.")
            enrollment.status = "enrolled"
            enrollment.save(update_fields=["status"])
        return Response(self.get_serializer(enrollment).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def progress(self, request, pk=None, **kwargs):
        enrollment = self.get_object()
        ser = s.ProgressSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        value = ser.validated_data["progress"]
        if enrollment.status == "cancelled":
            raise ValidationError("Cannot update progress of a cancelled enrollment.")
        enrollment.progress = value
        enrollment.status = "completed" if value == 100 else "enrolled"
        enrollment.save(update_fields=["progress", "status"])
        return Response(self.get_serializer(enrollment).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None, **kwargs):
        enrollment = self.get_object()
        if enrollment.status == "completed":
            raise ValidationError("A completed enrollment cannot be cancelled.")
        enrollment.status = "cancelled"
        enrollment.save(update_fields=["status"])
        return Response(self.get_serializer(enrollment).data)


# --------------------------------------------------------------------------
# Batches & attendance
# --------------------------------------------------------------------------
class BatchViewSet(ScopedViewSet):
    queryset = m.Batch.objects.select_related("course", "trainer")
    serializer_class = s.BatchSerializer
    read_roles = {"admin", "trainer", "student"}
    action_roles = {"students": {"admin", "trainer"}}
    search_fields = ["code", "name", "course__course_name"]
    ordering_fields = ["start_date", "code", "created_at"]
    filterset_fields = {"status": ["exact"], "course": ["exact"], "trainer": ["exact"], "start_date": ["gte", "lte"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(trainer=t) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(students__user=self.request.user)

    @action(detail=True, methods=["get"])
    def students(self, request, pk=None, **kwargs):
        batch = self.get_object()
        return Response(s.StudentSerializer(batch.students.all(), many=True).data)

    @action(detail=True, methods=["post"], url_path="add-students")
    def add_students(self, request, pk=None, **kwargs):
        batch = self.get_object()
        ser = s.StudentIdsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ids = set(ser.validated_data["student_ids"])
        found = Student.objects.filter(id__in=ids, is_active=True)
        if found.count() != len(ids):
            raise ValidationError("One or more students do not exist or are inactive.")
        enrolled = set(Enrollment.objects.filter(course=batch.course, student_id__in=ids)
                       .exclude(status="cancelled").values_list("student_id", flat=True))
        if enrolled != ids:
            raise ValidationError("All students must be enrolled in the batch's course.")
        with transaction.atomic():
            locked = m.Batch.all_objects.select_for_update().get(pk=batch.pk)
            current = set(locked.students.values_list("id", flat=True))
            if len(current | ids) > locked.capacity:
                raise ValidationError(f"Batch capacity ({locked.capacity}) would be exceeded.")
            locked.students.add(*ids)
        return Response(self.get_serializer(batch).data)

    @action(detail=True, methods=["post"], url_path="remove-students")
    def remove_students(self, request, pk=None, **kwargs):
        batch = self.get_object()
        ser = s.StudentIdsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        batch.students.remove(*ser.validated_data["student_ids"])
        return Response(self.get_serializer(batch).data)


class AttendanceViewSet(ScopedViewSet):
    queryset = m.Attendance.objects.select_related("student", "batch")
    serializer_class = s.AttendanceSerializer
    read_roles = {"admin", "trainer", "student"}
    write_roles = {"admin", "trainer"}
    action_roles = {"destroy": {"admin"}, "summary": {"admin", "trainer", "student"}, "bulk": {"admin", "trainer"}}
    search_fields = ["student__full_name", "student__student_id"]
    ordering_fields = ["date", "created_at"]
    filterset_fields = {"batch": ["exact"], "student": ["exact"], "status": ["exact"], "date": ["exact", "gte", "lte"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(batch__trainer=t) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(student__user=self.request.user)

    def _check_batch_owner(self, batch):
        if effective_role(self.request.user) == "trainer" and batch.trainer_id != self.my_trainer().id:
            raise PermissionDenied("You can only mark attendance for your own batches.")

    def perform_create(self, serializer):
        self._check_batch_owner(serializer.validated_data["batch"])
        serializer.save(marked_by=self.request.user)

    def perform_update(self, serializer):
        self._check_batch_owner(serializer.validated_data.get("batch", serializer.instance.batch))
        serializer.save(marked_by=self.request.user)

    @action(detail=False, methods=["post"])
    def bulk(self, request, **kwargs):
        ser = s.BulkAttendanceSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        batch, date, records = ser.validated_data["batch"], ser.validated_data["date"], ser.validated_data["records"]
        self._check_batch_owner(batch)
        member_ids = set(batch.students.values_list("id", flat=True))
        bad = [r["student"].id for r in records if r["student"].id not in member_ids]
        if bad:
            raise ValidationError({"records": f"Students not in this batch: {sorted(bad)}"})
        with transaction.atomic():
            for r in records:
                m.Attendance.objects.update_or_create(
                    batch=batch, student=r["student"], date=date,
                    defaults={"status": r["status"], "remarks": r.get("remarks", ""), "marked_by": request.user},
                )
        return Response({"batch": batch.id, "date": date, "marked": len(records)}, status=status.HTTP_200_OK)

    @action(detail=False, methods=["get"])
    def summary(self, request, **kwargs):
        qs = self.get_queryset()
        batch = request.query_params.get("batch")
        if batch:
            try:
                qs = qs.filter(batch_id=int(batch))
            except ValueError:
                raise ValidationError({"batch": "Must be an integer."})
        rows = (qs.values("student_id", "student__full_name")
                .annotate(total=Count("id"), attended=Count("id", filter=Q(status__in=["present", "late"])))
                .order_by("student__full_name"))
        data = [{
            "student": r["student_id"], "student_name": r["student__full_name"], "total_days": r["total"],
            "attended": r["attended"], "percentage": round(100 * r["attended"] / r["total"], 1) if r["total"] else 0.0,
        } for r in rows]
        return Response(data)


# --------------------------------------------------------------------------
# Fees
# --------------------------------------------------------------------------
class PaymentViewSet(ScopedViewSet):
    queryset = m.Payment.objects.select_related("student", "course")
    serializer_class = s.PaymentSerializer
    read_roles = {"admin", "student"}
    action_roles = {"summary": {"admin", "student"}}
    search_fields = ["receipt_no", "transaction_ref", "student__full_name", "course__course_name"]
    ordering_fields = ["paid_on", "amount", "created_at"]
    filterset_fields = {"status": ["exact"], "method": ["exact"], "course": ["exact"], "student": ["exact"],
                        "paid_on": ["gte", "lte"]}

    def scope_student(self, qs):
        return qs.filter(student__user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(recorded_by=self.request.user)

    @action(detail=False, methods=["get"])
    def summary(self, request, **kwargs):
        if effective_role(request.user) == "student":
            student = self.my_student()
        else:
            try:
                student = Student.objects.get(pk=int(request.query_params.get("student", "")))
            except (ValueError, Student.DoesNotExist):
                raise ValidationError({"student": "A valid student id is required."})
        rows = reports.fee_summary_for(student)
        return Response({"student": student.id, "courses": rows})


# --------------------------------------------------------------------------
# Assignments & exams
# --------------------------------------------------------------------------
class AssignmentViewSet(ScopedViewSet):
    queryset = m.Assignment.objects.select_related("course", "batch")
    serializer_class = s.AssignmentSerializer
    read_roles = {"admin", "trainer", "student"}
    write_roles = {"admin", "trainer"}
    search_fields = ["title", "course__course_name"]
    ordering_fields = ["due_date", "created_at"]
    filterset_fields = {"course": ["exact"], "batch": ["exact"], "due_date": ["gte", "lte"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(course__trainer=t) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(course_id__in=self.enrolled_course_ids())

    def perform_create(self, serializer):
        self.require_trainer_owns_course(serializer.validated_data["course"])
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        self.require_trainer_owns_course(serializer.validated_data.get("course", serializer.instance.course))
        serializer.save()


class SubmissionViewSet(ScopedViewSet):
    queryset = m.Submission.objects.select_related("assignment", "student")
    serializer_class = s.SubmissionSerializer
    read_roles = {"admin", "trainer", "student"}
    action_roles = {
        "create": {"student"}, "update": {"student"}, "partial_update": {"student"},
        "destroy": {"admin"}, "grade": {"admin", "trainer"},
    }
    search_fields = ["student__full_name", "assignment__title"]
    ordering_fields = ["submitted_at", "marks"]
    filterset_fields = {"assignment": ["exact"], "status": ["exact"], "is_late": ["exact"], "student": ["exact"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(assignment__course__trainer=t) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(student__user=self.request.user)

    def perform_create(self, serializer):
        student = self.my_student()
        assignment = serializer.validated_data["assignment"]
        if not self.enrolled_course_ids().filter(course_id=assignment.course_id).exists():
            raise PermissionDenied("You are not enrolled in this assignment's course.")
        if m.Submission.objects.filter(assignment=assignment, student=student).exists():
            raise ValidationError("You have already submitted this assignment; edit your submission instead.")
        serializer.save(student=student, is_late=timezone.now() > assignment.due_date)

    def perform_update(self, serializer):
        if serializer.instance.status == "graded":
            raise ValidationError("A graded submission can no longer be changed.")
        new_assignment = serializer.validated_data.get("assignment")
        if new_assignment and new_assignment.pk != serializer.instance.assignment_id:
            raise ValidationError({"assignment": "Cannot move a submission to another assignment."})
        serializer.save()

    @action(detail=True, methods=["post"])
    def grade(self, request, pk=None, **kwargs):
        submission = self.get_object()
        ser = s.GradeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if ser.validated_data["marks"] > submission.assignment.max_marks:
            raise ValidationError({"marks": f"Marks cannot exceed {submission.assignment.max_marks}."})
        submission.marks = ser.validated_data["marks"]
        submission.feedback = ser.validated_data.get("feedback", "")
        submission.status = "graded"
        submission.graded_by = request.user
        submission.save(update_fields=["marks", "feedback", "status", "graded_by"])
        notify(submission.student.user, "Assignment graded",
               f"{submission.assignment.title}: {submission.marks}/{submission.assignment.max_marks}", kind="success")
        return Response(self.get_serializer(submission).data)


class ExamViewSet(ScopedViewSet):
    queryset = m.Exam.objects.select_related("course")
    serializer_class = s.ExamSerializer
    read_roles = {"admin", "trainer", "student"}
    write_roles = {"admin", "trainer"}
    search_fields = ["title", "course__course_name"]
    ordering_fields = ["exam_date", "created_at"]
    filterset_fields = {"course": ["exact"], "exam_date": ["exact", "gte", "lte"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(course__trainer=t) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(course_id__in=self.enrolled_course_ids())

    def perform_create(self, serializer):
        self.require_trainer_owns_course(serializer.validated_data["course"])
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        self.require_trainer_owns_course(serializer.validated_data.get("course", serializer.instance.course))
        serializer.save()


class ExamResultViewSet(ScopedViewSet):
    queryset = m.ExamResult.objects.select_related("exam", "student")
    serializer_class = s.ExamResultSerializer
    read_roles = {"admin", "trainer", "student"}
    write_roles = {"admin", "trainer"}
    search_fields = ["student__full_name", "exam__title"]
    ordering_fields = ["marks_obtained", "created_at"]
    filterset_fields = {"exam": ["exact"], "student": ["exact"], "passed": ["exact"], "grade": ["exact"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(exam__course__trainer=t) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(student__user=self.request.user)

    def perform_create(self, serializer):
        self.require_trainer_owns_course(serializer.validated_data["exam"].course)
        serializer.save()

    def perform_update(self, serializer):
        self.require_trainer_owns_course(serializer.validated_data.get("exam", serializer.instance.exam).course)
        serializer.save()


# --------------------------------------------------------------------------
# CRM
# --------------------------------------------------------------------------
class EnquiryViewSet(ScopedViewSet):
    throttle_scope = None
    queryset = m.Enquiry.objects.select_related("course_interest", "assigned_to")
    serializer_class = s.EnquirySerializer
    read_roles = {"admin"}
    search_fields = ["full_name", "email", "phone", "message"]
    ordering_fields = ["created_at", "follow_up_date", "status"]
    filterset_fields = {"status": ["exact"], "source": ["exact"], "course_interest": ["exact"],
                        "assigned_to": ["exact"], "follow_up_date": ["gte", "lte"]}

    def get_permissions(self):
        if self.action == "public":
            return [AllowAny()]
        return super().get_permissions()

    def get_serializer_class(self):
        return s.PublicEnquirySerializer if self.action == "public" else super().get_serializer_class()

    @action(detail=False, methods=["post"], throttle_classes=[ScopedRateThrottle], throttle_scope="enquiry")
    def public(self, request, **kwargs):
        """Anonymous website enquiry form."""
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(source="website")
        return Response({"detail": "Thank you! Our team will contact you shortly."}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def convert(self, request, pk=None, **kwargs):
        from accounts.views import _next_profile_id
        enquiry = self.get_object()
        if enquiry.status == "converted" and enquiry.converted_student_id:
            raise ValidationError("This enquiry has already been converted.")
        ser = s.ConvertEnquirySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            student = Student.objects.filter(email__iexact=enquiry.email).first()
            if student is None:
                student = Student.objects.create(
                    student_id=_next_profile_id(Student, "student_id", "ST"), full_name=enquiry.full_name,
                    email=enquiry.email.lower(), phone=enquiry.phone, enrollment_date=timezone.localdate(),
                    **ser.validated_data,
                )
            enquiry.status, enquiry.converted_student = "converted", student
            enquiry.save(update_fields=["status", "converted_student", "updated_at"])
        return Response({"student": student.id, "student_id": student.student_id}, status=status.HTTP_201_CREATED)


# --------------------------------------------------------------------------
# Placement
# --------------------------------------------------------------------------
class CompanyViewSet(ScopedViewSet):
    queryset = m.Company.objects.all()
    serializer_class = s.CompanySerializer
    read_roles = {"admin", "trainer", "student"}
    search_fields = ["name", "industry", "location"]
    ordering_fields = ["name", "created_at"]
    filterset_fields = {"is_active": ["exact"], "industry": ["exact"]}

    def scope_trainer(self, qs):
        return qs

    def scope_student(self, qs):
        return qs.filter(is_active=True)


class JobPostingViewSet(ScopedViewSet):
    queryset = m.JobPosting.objects.select_related("company")
    serializer_class = s.JobPostingSerializer
    read_roles = {"admin", "trainer", "student"}
    search_fields = ["title", "company__name", "skills_required", "location"]
    ordering_fields = ["created_at", "deadline", "salary_max"]
    filterset_fields = {"status": ["exact"], "job_type": ["exact"], "company": ["exact"], "deadline": ["gte", "lte"]}

    def scope_trainer(self, qs):
        return qs

    def scope_student(self, qs):
        today = timezone.localdate()
        return qs.filter(status="open").filter(Q(deadline__isnull=True) | Q(deadline__gte=today))

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class ResumeViewSet(ScopedViewSet):
    queryset = m.Resume.objects.select_related("student")
    serializer_class = s.ResumeSerializer
    read_roles = {"admin", "trainer", "student"}
    write_roles = {"admin", "student"}
    search_fields = ["title", "student__full_name"]
    ordering_fields = ["created_at"]
    filterset_fields = {"student": ["exact"], "is_primary": ["exact"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(student_id__in=_trainer_students(t)) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(student__user=self.request.user)

    def perform_create(self, serializer):
        if effective_role(self.request.user) == "student":
            serializer.save(student=self.my_student())
        elif serializer.validated_data.get("student") is None:
            raise ValidationError({"student": "This field is required."})
        else:
            serializer.save()

    def perform_update(self, serializer):
        if effective_role(self.request.user) == "student":
            serializer.save(student=self.my_student())
        else:
            serializer.save()


class ApplicationViewSet(ScopedViewSet):
    queryset = m.JobApplication.objects.select_related("job", "job__company", "student")
    serializer_class = s.ApplicationSerializer
    read_roles = {"admin", "trainer", "student"}
    action_roles = {"create": {"student"}, "withdraw": {"student"}, "set_status": {"admin"},
                    "update": {"admin"}, "partial_update": {"admin"}, "destroy": {"admin"}}
    search_fields = ["student__full_name", "job__title", "job__company__name"]
    ordering_fields = ["applied_at", "updated_at"]
    filterset_fields = {"status": ["exact"], "job": ["exact"], "student": ["exact"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(student_id__in=_trainer_students(t)) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(student__user=self.request.user)

    def perform_create(self, serializer):
        student = self.my_student()
        job = serializer.validated_data["job"]
        resume = serializer.validated_data.get("resume")
        if job.status != "open" or (job.deadline and job.deadline < timezone.localdate()):
            raise ValidationError({"job": "This job is no longer accepting applications."})
        if resume and resume.student_id != student.id:
            raise ValidationError({"resume": "Choose one of your own resumes."})
        if m.JobApplication.objects.filter(job=job, student=student).exists():
            raise ValidationError("You have already applied for this job.")
        serializer.save(student=student)

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None, **kwargs):
        app = self.get_object()
        if app.status in ("selected", "rejected", "withdrawn"):
            raise ValidationError("This application can no longer be withdrawn.")
        app.status = "withdrawn"
        app.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(app).data)

    @action(detail=True, methods=["post"], url_path="set-status")
    def set_status(self, request, pk=None, **kwargs):
        app = self.get_object()
        ser = s.ApplicationStatusSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        app.status = ser.validated_data["status"]
        app.interview_at = ser.validated_data.get("interview_at", app.interview_at)
        app.remarks = ser.validated_data.get("remarks", app.remarks)
        app.save()
        return Response(self.get_serializer(app).data)


class PlacementViewSet(ScopedViewSet):
    queryset = m.Placement.objects.select_related("student", "company", "job")
    serializer_class = s.PlacementSerializer
    read_roles = {"admin", "trainer", "student"}
    search_fields = ["student__full_name", "company__name", "role_title"]
    ordering_fields = ["created_at", "package_lpa"]
    filterset_fields = {"company": ["exact"], "student": ["exact"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(student_id__in=_trainer_students(t)) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(student__user=self.request.user)


# --------------------------------------------------------------------------
# Projects, certificates, notifications, audit
# --------------------------------------------------------------------------
class ProjectViewSet(ScopedViewSet):
    queryset = m.InternshipProject.objects.prefetch_related("students")
    serializer_class = s.ProjectSerializer
    read_roles = {"admin", "trainer", "student"}
    write_roles = {"admin", "trainer"}
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "start_date"]
    filterset_fields = {"status": ["exact"], "course": ["exact"], "trainer": ["exact"]}

    def scope_trainer(self, qs):
        t = get_trainer(self.request.user)
        return qs.filter(trainer=t) if t else qs.none()

    def scope_student(self, qs):
        return qs.filter(students__user=self.request.user)

    def perform_create(self, serializer):
        if effective_role(self.request.user) == "trainer":
            serializer.save(trainer=self.my_trainer())
        else:
            serializer.save()

    def perform_update(self, serializer):
        if effective_role(self.request.user) == "trainer":
            serializer.save(trainer=self.my_trainer())
        else:
            serializer.save()


class CertificateViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    throttle_scope = None
    queryset = m.Certificate.objects.select_related("student", "course")
    serializer_class = s.CertificateSerializer
    permission_classes = [IsAuthenticated, RolePermission]
    pagination_class = StandardPagination
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    read_roles = {"admin", "trainer", "student"}
    write_roles = {"admin", "trainer"}
    search_fields = ["certificate_no", "student__full_name", "course__course_name"]
    ordering_fields = ["issued_on"]
    filterset_fields = {"course": ["exact"], "student": ["exact"]}

    def get_permissions(self):
        if self.action == "verify":
            return [AllowAny()]
        return super().get_permissions()

    def get_queryset(self):
        qs = super().get_queryset()
        role = effective_role(self.request.user)
        if role == "admin":
            return qs
        if role == "trainer":
            t = get_trainer(self.request.user)
            return qs.filter(course__trainer=t) if t else qs.none()
        if role == "student":
            return qs.filter(student__user=self.request.user)
        return qs.none()

    @action(detail=False, methods=["post"])
    def issue(self, request, **kwargs):
        ser = s.IssueCertificateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        enrollment = ser.validated_data["enrollment"]
        trainer = get_trainer(request.user)
        if effective_role(request.user) == "trainer" and (not trainer or enrollment.course.trainer_id != trainer.id):
            raise PermissionDenied("You can only issue certificates for your own courses.")
        if enrollment.status != "completed":
            raise ValidationError("Certificates can only be issued for completed enrollments.")
        cert, created = m.Certificate.objects.get_or_create(
            student=enrollment.student, course=enrollment.course,
            defaults={"enrollment": enrollment, "issued_by": request.user},
        )
        if created or not cert.file:
            generate_certificate_pdf.delay(cert.pk)
            cert.refresh_from_db()
        return Response(s.CertificateSerializer(cert, context={"request": request}).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=False, methods=["get"], throttle_classes=[ScopedRateThrottle], throttle_scope="verify")
    def verify(self, request, **kwargs):
        number = request.query_params.get("number", "").strip()
        cert = m.Certificate.objects.select_related("student", "course").filter(certificate_no=number).first() if number else None
        if cert is None:
            return Response({"valid": False}, status=status.HTTP_404_NOT_FOUND)
        return Response({"valid": True, "certificate_no": cert.certificate_no, "student_name": cert.student.full_name,
                         "course_name": cert.course.course_name, "issued_on": cert.issued_on})


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = s.NotificationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = {"is_read": ["exact"], "kind": ["exact"]}
    queryset = Notification.objects.all()

    def get_queryset(self):
        if not self.request.user.is_authenticated:
            return Notification.objects.none()
        return Notification.objects.filter(user=self.request.user)

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None, **kwargs):
        note = self.get_object()
        note.is_read = True
        note.save(update_fields=["is_read"])
        return Response(self.get_serializer(note).data)

    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request, **kwargs):
        updated = self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({"updated": updated})


class AuditLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = AuditLog.objects.select_related("user")
    serializer_class = s.AuditLogSerializer
    permission_classes = [IsAuthenticated, RolePermission]
    pagination_class = StandardPagination
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    read_roles = {"admin"}
    search_fields = ["object_repr", "object_id", "user__username"]
    filterset_fields = {"action": ["exact"], "model_label": ["exact"], "created_at": ["gte", "lte"]}


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------
class AdminReportView(APIView):
    permission_classes = [IsAuthenticated, RolePermission]
    read_roles = {"admin"}


@extend_schema(responses=OpenApiTypes.OBJECT)
class DashboardStatsView(AdminReportView):
    def get(self, request, **kwargs):
        return Response(reports.dashboard_stats())


@extend_schema(responses=OpenApiTypes.OBJECT)
class RevenueReportView(AdminReportView):
    def get(self, request, **kwargs):
        return Response(reports.revenue_by_course())


@extend_schema(responses=OpenApiTypes.BINARY)
class EnrollmentExcelView(AdminReportView):
    def get(self, request, **kwargs):
        resp = HttpResponse(
            reports.enrollment_workbook_bytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = 'attachment; filename="skillsphere_report.xlsx"'
        return resp
