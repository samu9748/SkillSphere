import uuid
from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.validators import MinValueValidator, FileExtensionValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from core.models import SoftDeleteModel, TimeStampedModel
from core.validators import document_extensions, submission_extensions, validate_file_size


# --------------------------------------------------------------------------
# Batches & attendance
# --------------------------------------------------------------------------
class Batch(SoftDeleteModel):
    STATUS = [("upcoming", "Upcoming"), ("running", "Running"),
              ("completed", "Completed"), ("cancelled", "Cancelled")]

    code = models.CharField(max_length=30)
    name = models.CharField(max_length=120)
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="batches")
    trainer = models.ForeignKey("trainers.Trainer", null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="batches")
    students = models.ManyToManyField("students.Student", blank=True, related_name="batches")
    start_date = models.DateField()
    end_date = models.DateField()
    capacity = models.PositiveSmallIntegerField(default=30)
    schedule = models.CharField(max_length=120, blank=True, help_text="e.g. Mon-Fri 10:00-12:00")
    status = models.CharField(max_length=12, choices=STATUS, default="upcoming")

    class Meta:
        ordering = ["-start_date", "code"]
        verbose_name_plural = "batches"
        constraints = [
            models.UniqueConstraint(fields=["code"], condition=Q(is_deleted=False), name="uniq_active_batch_code"),
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="batch_end_after_start"),
            models.CheckConstraint(condition=Q(capacity__gt=0), name="batch_capacity_positive"),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class Attendance(models.Model):
    STATUS = [("present", "Present"), ("absent", "Absent"), ("late", "Late"), ("excused", "Excused")]

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="attendance")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=10, choices=STATUS, default="present")
    remarks = models.CharField(max_length=200, blank=True)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "student__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["batch", "student", "date"], name="uniq_attendance_per_day"),
        ]
        indexes = [models.Index(fields=["batch", "date"])]

    def __str__(self):
        return f"{self.student_id}@{self.date}: {self.status}"


# --------------------------------------------------------------------------
# Fees
# --------------------------------------------------------------------------
class Payment(SoftDeleteModel):
    METHODS = [("cash", "Cash"), ("upi", "UPI"), ("card", "Card"), ("bank", "Bank transfer"), ("online", "Online")]
    STATUS = [("completed", "Completed"), ("pending", "Pending"), ("failed", "Failed"), ("refunded", "Refunded")]

    receipt_no = models.CharField(max_length=30, unique=True, editable=False)
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="payments")
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    method = models.CharField(max_length=10, choices=METHODS, default="cash")
    status = models.CharField(max_length=10, choices=STATUS, default="completed")
    transaction_ref = models.CharField(max_length=60, blank=True)
    paid_on = models.DateField(default=timezone.localdate)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-paid_on", "-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive")]
        indexes = [models.Index(fields=["student", "course"])]

    def save(self, *args, **kwargs):
        if not self.receipt_no:
            self.receipt_no = f"RCPT-{timezone.localdate():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.receipt_no


# --------------------------------------------------------------------------
# Assignments & exams
# --------------------------------------------------------------------------
class Assignment(SoftDeleteModel):
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="assignments")
    batch = models.ForeignKey(Batch, null=True, blank=True, on_delete=models.SET_NULL, related_name="assignments")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    due_date = models.DateTimeField()
    max_marks = models.PositiveSmallIntegerField(default=100)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-due_date"]
        constraints = [models.CheckConstraint(condition=Q(max_marks__gt=0), name="assignment_max_marks_positive")]

    def __str__(self):
        return self.title


class Submission(models.Model):
    STATUS = [("submitted", "Submitted"), ("graded", "Graded")]

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="submissions")
    text = models.TextField(blank=True)
    file = models.FileField(upload_to="submissions/%Y/%m/", blank=True,
                            validators=[submission_extensions, validate_file_size])
    submitted_at = models.DateTimeField(auto_now_add=True)
    is_late = models.BooleanField(default=False)
    marks = models.PositiveSmallIntegerField(null=True, blank=True)
    feedback = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="submitted")
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [models.UniqueConstraint(fields=["assignment", "student"], name="uniq_submission")]

    def __str__(self):
        return f"{self.student_id} -> {self.assignment_id}"


class Exam(SoftDeleteModel):
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="exams")
    title = models.CharField(max_length=200)
    exam_date = models.DateField()
    total_marks = models.PositiveSmallIntegerField(default=100)
    pass_marks = models.PositiveSmallIntegerField(default=40)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-exam_date"]
        constraints = [
            models.CheckConstraint(condition=Q(total_marks__gt=0), name="exam_total_positive"),
            models.CheckConstraint(condition=Q(pass_marks__lte=F("total_marks")), name="exam_pass_lte_total"),
        ]

    def __str__(self):
        return self.title


def grade_for(percentage):
    for limit, grade in ((90, "A+"), (80, "A"), (70, "B"), (60, "C"), (50, "D")):
        if percentage >= limit:
            return grade
    return "F"


class ExamResult(models.Model):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="results")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="exam_results")
    marks_obtained = models.DecimalField(max_digits=6, decimal_places=2, validators=[MinValueValidator(0)])
    grade = models.CharField(max_length=3, blank=True, editable=False)
    passed = models.BooleanField(default=False, editable=False)
    remarks = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-exam__exam_date", "student__full_name"]
        constraints = [models.UniqueConstraint(fields=["exam", "student"], name="uniq_exam_result")]

    def clean(self):
        if self.exam_id and self.marks_obtained is not None and self.marks_obtained > self.exam.total_marks:
            raise ValidationError({"marks_obtained": "Marks cannot exceed the exam total."})

    def save(self, *args, **kwargs):
        self.clean()
        total = Decimal(self.exam.total_marks)
        self.grade = grade_for((Decimal(self.marks_obtained) / total) * 100)
        self.passed = Decimal(self.marks_obtained) >= Decimal(self.exam.pass_marks)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student_id}: {self.marks_obtained}"


# --------------------------------------------------------------------------
# CRM
# --------------------------------------------------------------------------
class Enquiry(SoftDeleteModel):
    SOURCES = [("website", "Website"), ("walkin", "Walk-in"), ("referral", "Referral"),
               ("social", "Social media"), ("other", "Other")]
    STATUS = [("new", "New"), ("contacted", "Contacted"), ("qualified", "Qualified"),
              ("converted", "Converted"), ("lost", "Lost")]

    full_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=15)
    course_interest = models.ForeignKey("courses.Course", null=True, blank=True,
                                        on_delete=models.SET_NULL, related_name="enquiries")
    source = models.CharField(max_length=10, choices=SOURCES, default="website")
    status = models.CharField(max_length=10, choices=STATUS, default="new", db_index=True)
    message = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="assigned_enquiries")
    converted_student = models.ForeignKey("students.Student", null=True, blank=True,
                                          on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "enquiries"

    def __str__(self):
        return f"{self.full_name} ({self.status})"


# --------------------------------------------------------------------------
# Placement
# --------------------------------------------------------------------------
class Company(SoftDeleteModel):
    name = models.CharField(max_length=150)
    industry = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    contact_person = models.CharField(max_length=100, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=15, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"
        constraints = [models.UniqueConstraint(fields=["name"], condition=Q(is_deleted=False), name="uniq_active_company")]

    def __str__(self):
        return self.name


class JobPosting(SoftDeleteModel):
    TYPES = [("full_time", "Full-time"), ("internship", "Internship"), ("part_time", "Part-time")]
    STATUS = [("open", "Open"), ("closed", "Closed")]

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="jobs")
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    job_type = models.CharField(max_length=12, choices=TYPES, default="full_time")
    skills_required = models.CharField(max_length=300, blank=True)
    salary_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    salary_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    deadline = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=6, choices=STATUS, default="open", db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(salary_min__isnull=True) | Q(salary_max__isnull=True) | Q(salary_max__gte=F("salary_min")),
                name="job_salary_range_valid",
            ),
        ]

    def __str__(self):
        return f"{self.title} @ {self.company_id}"


class Resume(SoftDeleteModel):
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="resumes")
    title = models.CharField(max_length=120)
    file = models.FileField(upload_to="resumes/%Y/%m/", validators=[document_extensions, validate_file_size])
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_primary", "-created_at"]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.is_primary and not self.is_deleted:
            Resume.objects.filter(student=self.student, is_primary=True).exclude(pk=self.pk).update(is_primary=False)

    def __str__(self):
        return self.title


class JobApplication(models.Model):
    STATUS = [("applied", "Applied"), ("shortlisted", "Shortlisted"),
              ("interview", "Interview scheduled"), ("selected", "Selected"),
              ("rejected", "Rejected"), ("withdrawn", "Withdrawn")]

    job = models.ForeignKey(JobPosting, on_delete=models.CASCADE, related_name="applications")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="applications")
    resume = models.ForeignKey(Resume, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=12, choices=STATUS, default="applied", db_index=True)
    interview_at = models.DateTimeField(null=True, blank=True)
    remarks = models.CharField(max_length=300, blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-applied_at"]
        constraints = [models.UniqueConstraint(fields=["job", "student"], name="uniq_application")]

    def __str__(self):
        return f"{self.student_id} -> {self.job_id} ({self.status})"


class Placement(models.Model):
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="placements")
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="placements")
    job = models.ForeignKey(JobPosting, null=True, blank=True, on_delete=models.SET_NULL, related_name="placements")
    application = models.OneToOneField(JobApplication, null=True, blank=True,
                                       on_delete=models.SET_NULL, related_name="placement")
    role_title = models.CharField(max_length=150, blank=True)
    package_lpa = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    joined_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student_id} placed at {self.company_id}"


# --------------------------------------------------------------------------
# Internship projects, certificates, photos
# --------------------------------------------------------------------------
class InternshipProject(SoftDeleteModel):
    STATUS = [("proposed", "Proposed"), ("in_progress", "In progress"),
              ("submitted", "Submitted"), ("completed", "Completed")]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    course = models.ForeignKey("courses.Course", null=True, blank=True, on_delete=models.SET_NULL, related_name="projects")
    trainer = models.ForeignKey("trainers.Trainer", null=True, blank=True, on_delete=models.SET_NULL, related_name="projects")
    students = models.ManyToManyField("students.Student", blank=True, related_name="projects")
    status = models.CharField(max_length=12, choices=STATUS, default="proposed")
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    repo_url = models.URLField(blank=True)
    grade = models.CharField(max_length=5, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class Certificate(TimeStampedModel):
    certificate_no = models.CharField(max_length=30, unique=True, editable=False)
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="certificates")
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="certificates")
    enrollment = models.OneToOneField("courses.Enrollment", null=True, blank=True,
                                      on_delete=models.SET_NULL, related_name="certificate")
    issued_on = models.DateField(default=timezone.localdate)
    file = models.FileField(upload_to="certificates/%Y/%m/", blank=True)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-issued_on", "-id"]
        constraints = [models.UniqueConstraint(fields=["student", "course"], name="uniq_certificate")]

    def save(self, *args, **kwargs):
        if not self.certificate_no:
            self.certificate_no = f"SS-{timezone.localdate():%Y}-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.certificate_no


class ProfilePhoto(TimeStampedModel):
    MAX_SIDE = 512

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="photo")
    image = models.ImageField(upload_to="photos/", validators=[
        FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_file_size])

    def save(self, *args, **kwargs):
        """Resize the uploaded image so its longest side is at most 512px."""
        from PIL import Image
        if self.image and not getattr(self.image, "_committed", True):
            img = Image.open(self.image)
            img.load()
            fmt = "PNG" if (img.format or "").upper() == "PNG" else "JPEG"
            if fmt == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            img.thumbnail((self.MAX_SIDE, self.MAX_SIDE))
            buffer = BytesIO()
            img.save(buffer, format=fmt, quality=88)
            ext = "png" if fmt == "PNG" else "jpg"
            self.image.save(f"user_{self.user_id}.{ext}", ContentFile(buffer.getvalue()), save=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"photo of {self.user_id}"
