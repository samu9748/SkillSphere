from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from accounts import api as auth_api

from . import api

router = DefaultRouter()
for prefix, viewset, basename in [
    ("students", api.StudentViewSet, "student"), ("trainers", api.TrainerViewSet, "trainer"),
    ("enrollments", api.EnrollmentViewSet, "enrollment"), ("batches", api.BatchViewSet, "batch"),
    ("attendance", api.AttendanceViewSet, "attendance"), ("payments", api.PaymentViewSet, "payment"),
    ("assignments", api.AssignmentViewSet, "assignment"), ("submissions", api.SubmissionViewSet, "submission"),
    ("exams", api.ExamViewSet, "exam"), ("exam-results", api.ExamResultViewSet, "exam-result"),
    ("enquiries", api.EnquiryViewSet, "enquiry"), ("companies", api.CompanyViewSet, "company"),
    ("jobs", api.JobPostingViewSet, "job"), ("applications", api.ApplicationViewSet, "application"),
    ("placements", api.PlacementViewSet, "placement"), ("resumes", api.ResumeViewSet, "resume"),
    ("projects", api.ProjectViewSet, "project"), ("certificates", api.CertificateViewSet, "certificate"),
    ("notifications", api.NotificationViewSet, "notification"), ("audit-logs", api.AuditLogViewSet, "audit-log"),
]:
    router.register(prefix, viewset, basename=basename)

urlpatterns = [
    path("auth/login/", auth_api.SkillSphereTokenView.as_view(), name="v1_login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="v1_refresh"),
    path("auth/register/", auth_api.RegisterView.as_view(), name="v1_register"),
    path("auth/me/", auth_api.MeView.as_view(), name="v1_me"),
    path("auth/change-password/", auth_api.ChangePasswordView.as_view(), name="v1_change_password"),
    path("auth/logout/", auth_api.LogoutView.as_view(), name="v1_logout"),
    path("auth/photo/", auth_api.PhotoView.as_view(), name="v1_photo"),
    path("reports/dashboard/", api.DashboardStatsView.as_view(), name="report_dashboard"),
    path("reports/revenue/", api.RevenueReportView.as_view(), name="report_revenue"),
    path("reports/enrollments.xlsx", api.EnrollmentExcelView.as_view(), name="report_enrollments_xlsx"),
] + router.urls
