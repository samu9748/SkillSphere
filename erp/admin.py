from django.contrib import admin

from core.admin import SoftDeleteAdmin

from . import models as m


@admin.register(m.Batch)
class BatchAdmin(SoftDeleteAdmin):
    list_display = ("code", "name", "course", "trainer", "start_date", "end_date", "status", "capacity", "is_deleted")
    list_filter = ("status", "is_deleted", "course")
    search_fields = ("code", "name")
    filter_horizontal = ("students",)


@admin.register(m.Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("date", "batch", "student", "status", "marked_by")
    list_filter = ("status", "date", "batch")
    search_fields = ("student__full_name", "student__student_id")


@admin.register(m.Payment)
class PaymentAdmin(SoftDeleteAdmin):
    list_display = ("receipt_no", "student", "course", "amount", "method", "status", "paid_on", "is_deleted")
    list_filter = ("status", "method", "is_deleted")
    search_fields = ("receipt_no", "transaction_ref", "student__full_name")
    readonly_fields = ("receipt_no",)


@admin.register(m.Assignment)
class AssignmentAdmin(SoftDeleteAdmin):
    list_display = ("title", "course", "due_date", "max_marks", "is_deleted")
    list_filter = ("course", "is_deleted")
    search_fields = ("title",)


@admin.register(m.Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ("assignment", "student", "status", "marks", "is_late", "submitted_at")
    list_filter = ("status", "is_late")


@admin.register(m.Exam)
class ExamAdmin(SoftDeleteAdmin):
    list_display = ("title", "course", "exam_date", "total_marks", "pass_marks", "is_deleted")
    list_filter = ("course", "is_deleted")


@admin.register(m.ExamResult)
class ExamResultAdmin(admin.ModelAdmin):
    list_display = ("exam", "student", "marks_obtained", "grade", "passed")
    list_filter = ("grade", "passed", "exam")
    readonly_fields = ("grade", "passed")


@admin.register(m.Enquiry)
class EnquiryAdmin(SoftDeleteAdmin):
    list_display = ("full_name", "email", "phone", "course_interest", "status", "source", "follow_up_date", "is_deleted")
    list_filter = ("status", "source", "is_deleted")
    search_fields = ("full_name", "email", "phone")


@admin.register(m.Company)
class CompanyAdmin(SoftDeleteAdmin):
    list_display = ("name", "industry", "location", "is_active", "is_deleted")
    search_fields = ("name",)


@admin.register(m.JobPosting)
class JobPostingAdmin(SoftDeleteAdmin):
    list_display = ("title", "company", "job_type", "status", "deadline", "is_deleted")
    list_filter = ("status", "job_type", "is_deleted")
    search_fields = ("title", "company__name")


@admin.register(m.Resume)
class ResumeAdmin(SoftDeleteAdmin):
    list_display = ("title", "student", "is_primary", "created_at", "is_deleted")


@admin.register(m.JobApplication)
class JobApplicationAdmin(admin.ModelAdmin):
    list_display = ("job", "student", "status", "interview_at", "applied_at")
    list_filter = ("status",)


@admin.register(m.Placement)
class PlacementAdmin(admin.ModelAdmin):
    list_display = ("student", "company", "role_title", "package_lpa", "joined_on")


@admin.register(m.InternshipProject)
class InternshipProjectAdmin(SoftDeleteAdmin):
    list_display = ("title", "course", "trainer", "status", "is_deleted")
    list_filter = ("status", "is_deleted")
    filter_horizontal = ("students",)


@admin.register(m.Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("certificate_no", "student", "course", "issued_on")
    readonly_fields = ("certificate_no",)
    search_fields = ("certificate_no", "student__full_name")


@admin.register(m.ProfilePhoto)
class ProfilePhotoAdmin(admin.ModelAdmin):
    list_display = ("user", "updated_at")
