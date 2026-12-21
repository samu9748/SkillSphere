from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from core.models import AuditLog, Notification
from core.serializers import SanitizedModelSerializer
from courses.models import Enrollment
from students.models import Student
from trainers.models import Trainer

from . import models as m


class StudentSerializer(SanitizedModelSerializer):
    class Meta:
        model = Student
        fields = ["id", "user", "student_id", "full_name", "email", "phone", "gender", "date_of_birth",
                  "address", "enrollment_date", "qualification", "is_active", "created_at"]
        read_only_fields = ["id", "user", "created_at"]


class StudentSelfSerializer(SanitizedModelSerializer):
    class Meta:
        model = Student
        fields = ["id", "student_id", "full_name", "email", "phone", "gender", "date_of_birth",
                  "address", "qualification", "enrollment_date"]
        read_only_fields = ["id", "student_id", "email", "gender", "date_of_birth", "enrollment_date"]


class TrainerSerializer(SanitizedModelSerializer):
    class Meta:
        model = Trainer
        fields = ["id", "user", "trainer_id", "full_name", "email", "phone", "gender", "specialization",
                  "qualification", "experience", "joining_date", "address", "is_active", "created_at"]
        read_only_fields = ["id", "user", "created_at"]


class EnrollmentSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    course_name = serializers.CharField(source="course.course_name", read_only=True)

    class Meta:
        model = Enrollment
        fields = ["id", "student", "student_name", "course", "course_name", "enrollment_date",
                  "status", "progress", "created_at"]
        read_only_fields = ["id", "created_at", "student_name", "course_name"]
        extra_kwargs = {"student": {"required": False}, "status": {"required": False}}
        validators = []  # uniqueness handled in the view (re-activation of cancelled rows)


class ProgressSerializer(serializers.Serializer):
    progress = serializers.IntegerField(min_value=0, max_value=100)


class BatchSerializer(SanitizedModelSerializer):
    course_name = serializers.CharField(source="course.course_name", read_only=True)
    trainer_name = serializers.CharField(source="trainer.full_name", read_only=True, default=None)
    student_count = serializers.IntegerField(source="students.count", read_only=True)

    class Meta:
        model = m.Batch
        fields = ["id", "code", "name", "course", "course_name", "trainer", "trainer_name", "start_date",
                  "end_date", "capacity", "schedule", "status", "student_count", "created_at"]
        read_only_fields = ["id", "created_at"]
        extra_kwargs = {"capacity": {"min_value": 1}}

    def validate_code(self, value):
        qs = m.Batch.objects.filter(code=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A batch with this code already exists.")
        return value

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "End date cannot be before start date."})
        return attrs


class StudentIdsSerializer(serializers.Serializer):
    student_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=200)


class AttendanceSerializer(SanitizedModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)

    class Meta:
        model = m.Attendance
        fields = ["id", "batch", "student", "student_name", "date", "status", "remarks", "marked_by", "created_at"]
        read_only_fields = ["id", "marked_by", "created_at"]
        validators = []

    def validate(self, attrs):
        batch = attrs.get("batch", getattr(self.instance, "batch", None))
        student = attrs.get("student", getattr(self.instance, "student", None))
        if batch and student and not batch.students.filter(pk=student.pk).exists():
            raise serializers.ValidationError("Student is not a member of this batch.")
        date = attrs.get("date", getattr(self.instance, "date", None))
        if date and date > timezone.localdate():
            raise serializers.ValidationError({"date": "Attendance cannot be marked for a future date."})
        if batch and student and date:
            dup = m.Attendance.objects.filter(batch=batch, student=student, date=date)
            if self.instance:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                raise serializers.ValidationError("Attendance already marked for this student on this date.")
        return attrs


class BulkAttendanceRecord(serializers.Serializer):
    student = serializers.PrimaryKeyRelatedField(queryset=Student.objects.all())
    status = serializers.ChoiceField(choices=m.Attendance.STATUS)
    remarks = serializers.CharField(required=False, allow_blank=True, max_length=200)


class BulkAttendanceSerializer(serializers.Serializer):
    batch = serializers.PrimaryKeyRelatedField(queryset=m.Batch.objects.all())
    date = serializers.DateField(default=timezone.localdate)
    records = BulkAttendanceRecord(many=True, allow_empty=False)

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Attendance cannot be marked for a future date.")
        return value


class PaymentSerializer(SanitizedModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    course_name = serializers.CharField(source="course.course_name", read_only=True)

    class Meta:
        model = m.Payment
        fields = ["id", "receipt_no", "student", "student_name", "course", "course_name", "amount", "method",
                  "status", "transaction_ref", "paid_on", "recorded_by", "created_at"]
        read_only_fields = ["id", "receipt_no", "recorded_by", "created_at"]

    def validate(self, attrs):
        student = attrs.get("student", getattr(self.instance, "student", None))
        course = attrs.get("course", getattr(self.instance, "course", None))
        if student and course and not Enrollment.objects.filter(student=student, course=course).exclude(status="cancelled").exists():
            raise serializers.ValidationError("Student is not enrolled in this course.")
        return attrs


class AssignmentSerializer(SanitizedModelSerializer):
    course_name = serializers.CharField(source="course.course_name", read_only=True)
    submission_count = serializers.IntegerField(source="submissions.count", read_only=True)

    class Meta:
        model = m.Assignment
        fields = ["id", "course", "course_name", "batch", "title", "description", "due_date", "max_marks",
                  "submission_count", "created_by", "created_at"]
        read_only_fields = ["id", "created_by", "created_at"]
        extra_kwargs = {"max_marks": {"min_value": 1}}

    def validate(self, attrs):
        course = attrs.get("course", getattr(self.instance, "course", None))
        batch = attrs.get("batch", getattr(self.instance, "batch", None))
        if batch and course and batch.course_id != course.id:
            raise serializers.ValidationError({"batch": "Batch does not belong to this course."})
        return attrs


class SubmissionSerializer(SanitizedModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    assignment_title = serializers.CharField(source="assignment.title", read_only=True)

    class Meta:
        model = m.Submission
        fields = ["id", "assignment", "assignment_title", "student", "student_name", "text", "file",
                  "submitted_at", "is_late", "marks", "feedback", "status", "graded_by"]
        read_only_fields = ["id", "student", "submitted_at", "is_late", "marks", "feedback", "status", "graded_by"]
        validators = []

    def validate(self, attrs):
        if not attrs.get("text") and not attrs.get("file") and not (self.instance and (self.instance.text or self.instance.file)):
            raise serializers.ValidationError("Provide an answer text or upload a file.")
        return attrs


class GradeSerializer(serializers.Serializer):
    marks = serializers.IntegerField(min_value=0)
    feedback = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class ExamSerializer(SanitizedModelSerializer):
    course_name = serializers.CharField(source="course.course_name", read_only=True)

    class Meta:
        model = m.Exam
        fields = ["id", "course", "course_name", "title", "exam_date", "total_marks", "pass_marks",
                  "created_by", "created_at"]
        read_only_fields = ["id", "created_by", "created_at"]
        extra_kwargs = {"total_marks": {"min_value": 1}}

    def validate(self, attrs):
        total = attrs.get("total_marks", getattr(self.instance, "total_marks", 100))
        passing = attrs.get("pass_marks", getattr(self.instance, "pass_marks", 40))
        if passing > total:
            raise serializers.ValidationError({"pass_marks": "Pass marks cannot exceed total marks."})
        return attrs


class ExamResultSerializer(SanitizedModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    exam_title = serializers.CharField(source="exam.title", read_only=True)

    class Meta:
        model = m.ExamResult
        fields = ["id", "exam", "exam_title", "student", "student_name", "marks_obtained", "grade", "passed",
                  "remarks", "created_at"]
        read_only_fields = ["id", "grade", "passed", "created_at"]
        validators = []

    def validate(self, attrs):
        exam = attrs.get("exam", getattr(self.instance, "exam", None))
        student = attrs.get("student", getattr(self.instance, "student", None))
        marks = attrs.get("marks_obtained", getattr(self.instance, "marks_obtained", None))
        if exam and marks is not None and Decimal(marks) > exam.total_marks:
            raise serializers.ValidationError({"marks_obtained": f"Marks cannot exceed {exam.total_marks}."})
        if exam and student and not Enrollment.objects.filter(student=student, course=exam.course).exclude(status="cancelled").exists():
            raise serializers.ValidationError("Student is not enrolled in this exam's course.")
        if exam and student:
            dup = m.ExamResult.objects.filter(exam=exam, student=student)
            if self.instance:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                raise serializers.ValidationError("A result already exists for this student and exam.")
        return attrs


class EnquirySerializer(SanitizedModelSerializer):
    course_interest_name = serializers.CharField(source="course_interest.course_name", read_only=True, default=None)

    class Meta:
        model = m.Enquiry
        fields = ["id", "full_name", "email", "phone", "course_interest", "course_interest_name", "source",
                  "status", "message", "notes", "follow_up_date", "assigned_to", "converted_student", "created_at"]
        read_only_fields = ["id", "converted_student", "created_at"]


class PublicEnquirySerializer(SanitizedModelSerializer):
    class Meta:
        model = m.Enquiry
        fields = ["full_name", "email", "phone", "course_interest", "message"]


class ConvertEnquirySerializer(serializers.Serializer):
    gender = serializers.ChoiceField(choices=Student.GENDER_CHOICES)
    date_of_birth = serializers.DateField()
    address = serializers.CharField(max_length=500)
    qualification = serializers.CharField(max_length=150)

    def validate_date_of_birth(self, value):
        if value >= timezone.localdate():
            raise serializers.ValidationError("Date of birth must be in the past.")
        return value


class CompanySerializer(SanitizedModelSerializer):
    class Meta:
        model = m.Company
        fields = ["id", "name", "industry", "website", "location", "contact_person", "contact_email",
                  "contact_phone", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_name(self, value):
        qs = m.Company.objects.filter(name=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A company with this name already exists.")
        return value


class JobPostingSerializer(SanitizedModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)

    class Meta:
        model = m.JobPosting
        fields = ["id", "company", "company_name", "title", "description", "location", "job_type",
                  "skills_required", "salary_min", "salary_max", "deadline", "status", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        low = attrs.get("salary_min", getattr(self.instance, "salary_min", None))
        high = attrs.get("salary_max", getattr(self.instance, "salary_max", None))
        if low is not None and high is not None and high < low:
            raise serializers.ValidationError({"salary_max": "Maximum salary cannot be below the minimum."})
        return attrs


class ResumeSerializer(SanitizedModelSerializer):
    class Meta:
        model = m.Resume
        fields = ["id", "student", "title", "file", "is_primary", "created_at"]
        read_only_fields = ["id", "created_at"]
        extra_kwargs = {"student": {"required": False}}


class ApplicationSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(source="job.title", read_only=True)
    company_name = serializers.CharField(source="job.company.name", read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)

    class Meta:
        model = m.JobApplication
        fields = ["id", "job", "job_title", "company_name", "student", "student_name", "resume", "status",
                  "interview_at", "remarks", "applied_at", "updated_at"]
        read_only_fields = ["id", "student", "status", "interview_at", "remarks", "applied_at", "updated_at"]
        validators = []


class ApplicationStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=m.JobApplication.STATUS)
    interview_at = serializers.DateTimeField(required=False, allow_null=True)
    remarks = serializers.CharField(required=False, allow_blank=True, max_length=300)

    def validate(self, attrs):
        if attrs["status"] == "interview" and not attrs.get("interview_at"):
            raise serializers.ValidationError({"interview_at": "Interview date/time is required."})
        return attrs


class PlacementSerializer(SanitizedModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)

    class Meta:
        model = m.Placement
        fields = ["id", "student", "student_name", "company", "company_name", "job", "application", "role_title",
                  "package_lpa", "joined_on", "created_at"]
        read_only_fields = ["id", "created_at"]


class ProjectSerializer(SanitizedModelSerializer):
    class Meta:
        model = m.InternshipProject
        fields = ["id", "title", "description", "course", "trainer", "students", "status", "start_date",
                  "end_date", "repo_url", "grade", "created_at"]
        read_only_fields = ["id", "created_at"]
        extra_kwargs = {"trainer": {"required": False}}


class CertificateSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    course_name = serializers.CharField(source="course.course_name", read_only=True)

    class Meta:
        model = m.Certificate
        fields = ["id", "certificate_no", "student", "student_name", "course", "course_name", "enrollment",
                  "issued_on", "file"]
        read_only_fields = fields


class IssueCertificateSerializer(serializers.Serializer):
    enrollment = serializers.PrimaryKeyRelatedField(queryset=Enrollment.objects.select_related("student", "course"))


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "title", "message", "kind", "is_read", "created_at"]
        read_only_fields = ["id", "title", "message", "kind", "created_at"]


class AuditLogSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = ["id", "username", "action", "model_label", "object_id", "object_repr", "changes",
                  "request_id", "created_at"]
