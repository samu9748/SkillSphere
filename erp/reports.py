"""Reporting helpers: cached dashboard stats, revenue and Excel export."""
from decimal import Decimal
from io import BytesIO

from django.db.models import Count, Q, Sum
from openpyxl import Workbook

from core.cache import cached_stats
from courses.models import Course, Enrollment
from students.models import Student
from trainers.models import Trainer

def money(value):
    return f"{Decimal(value or 0):.2f}"


from .models import Batch, Certificate, Enquiry, JobPosting, Payment, Placement


def _build_dashboard():
    revenue = Payment.objects.filter(status="completed").aggregate(t=Sum("amount"))["t"] or Decimal("0")
    by_status = dict(Enquiry.objects.values_list("status").annotate(n=Count("id")))
    top = (
        Course.objects.annotate(n=Count("enrollments", filter=~Q(enrollments__status="cancelled")))
        .order_by("-n", "course_name")[:10]
    )
    return {
        "students": Student.objects.filter(is_active=True).count(),
        "trainers": Trainer.objects.filter(is_active=True).count(),
        "active_courses": Course.objects.filter(status="active").count(),
        "active_enrollments": Enrollment.objects.exclude(status="cancelled").count(),
        "running_batches": Batch.objects.filter(status="running").count(),
        "revenue_total": money(revenue),
        "open_enquiries": Enquiry.objects.filter(status__in=["new", "contacted", "qualified"]).count(),
        "enquiries_by_status": by_status,
        "open_jobs": JobPosting.objects.filter(status="open").count(),
        "placements": Placement.objects.count(),
        "certificates_issued": Certificate.objects.count(),
        "top_courses": [{"course": c.course_name, "enrollments": c.n} for c in top],
    }


def dashboard_stats():
    return cached_stats("dashboard", _build_dashboard)


def revenue_by_course():
    rows = (
        Payment.objects.filter(status="completed")
        .values("course__course_id", "course__course_name")
        .annotate(total=Sum("amount"), payments=Count("id"))
        .order_by("-total")
    )
    return [
        {"course_id": r["course__course_id"], "course": r["course__course_name"],
         "total": money(r["total"]), "payments": r["payments"]}
        for r in rows
    ]


def fee_summary_for(student, enrollments=None):
    """Per-course fee, paid and due amounts for one student."""
    enrollments = enrollments if enrollments is not None else (
        Enrollment.objects.filter(student=student).exclude(status="cancelled").select_related("course")
    )
    paid = dict(
        Payment.objects.filter(student=student, status="completed")
        .values_list("course_id").annotate(t=Sum("amount"))
    )
    rows = []
    for e in enrollments:
        paid_amount = paid.get(e.course_id) or Decimal("0")
        rows.append({
            "course": e.course_id,
            "course_name": e.course.course_name,
            "fees": money(e.course.fees),
            "paid": money(paid_amount),
            "due": money(max(Decimal(e.course.fees) - paid_amount, Decimal("0"))),
        })
    return rows


def _safe_cell(value):
    """Neutralise spreadsheet formula injection (CSV/Excel injection)."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def enrollment_workbook_bytes():
    wb = Workbook()
    ws = wb.active
    ws.title = "Enrollments"
    ws.append(["Student ID", "Student", "Course", "Status", "Progress %", "Enrolled on"])
    for e in Enrollment.objects.select_related("student", "course").order_by("course__course_name", "student__full_name"):
        ws.append([_safe_cell(e.student.student_id), _safe_cell(e.student.full_name),
                   _safe_cell(e.course.course_name), e.status, e.progress, e.enrollment_date])
    ws2 = wb.create_sheet("Revenue")
    ws2.append(["Course ID", "Course", "Payments", "Total collected"])
    for r in revenue_by_course():
        ws2.append([_safe_cell(r["course_id"]), _safe_cell(r["course"]), r["payments"], float(r["total"])])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
