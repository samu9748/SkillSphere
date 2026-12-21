"""Celery tasks: certificates, scheduled reports and reminders."""
import logging
from collections import defaultdict
from decimal import Decimal

from celery import shared_task
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.mail import send_mail
from django.db.models import Sum

from core.notifications import notify
from courses.models import Enrollment

from .certificates import build_certificate_pdf
from .models import Certificate, Payment
from .reports import _build_dashboard

logger = logging.getLogger(__name__)


@shared_task(bind=True, autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def generate_certificate_pdf(self, certificate_id):
    cert = Certificate.objects.select_related("student", "course").filter(pk=certificate_id).first()
    if cert is None:
        logger.warning("certificate %s vanished before PDF generation", certificate_id)
        return None
    cert.file.save(f"{cert.certificate_no}.pdf", ContentFile(build_certificate_pdf(cert)), save=True)
    notify(cert.student.user, "Your certificate is ready",
           f"Certificate {cert.certificate_no} for {cert.course.course_name} has been issued.",
           kind="success", email=True)
    return cert.certificate_no


@shared_task
def send_fee_due_reminders():
    """Notify students who still owe fees on an active enrollment."""
    paid = defaultdict(lambda: Decimal("0"))
    for student_id, course_id, total in (
        Payment.objects.filter(status="completed").values_list("student_id", "course_id").annotate(t=Sum("amount"))
    ):
        paid[(student_id, course_id)] = total
    sent = 0
    for e in Enrollment.objects.exclude(status="cancelled").select_related("student__user", "course"):
        due = Decimal(e.course.fees) - paid[(e.student_id, e.course_id)]
        if due > 0 and e.student.user_id:
            notify(e.student.user, "Fee reminder",
                   f"Outstanding fee for {e.course.course_name}: {due}", kind="warning", email=True)
            sent += 1
    return sent


@shared_task
def generate_daily_report():
    """Build the dashboard snapshot and email it to superusers."""
    stats = _build_dashboard()
    recipients = list(
        get_user_model().objects.filter(is_superuser=True, is_active=True).exclude(email="")
        .values_list("email", flat=True)
    )
    if recipients:
        body = "\n".join(f"{k}: {v}" for k, v in stats.items() if not isinstance(v, (list, dict)))
        send_mail("SkillSphere daily report", body, None, recipients, fail_silently=True)
    return stats
