"""Celery tasks shared across apps (tasks 49, 160, 161, 164)."""
import logging

from celery import shared_task
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
)
def send_email_task(self, subject, message, recipients):
    """Send an email in the background; transient network errors are retried."""
    sent = send_mail(subject, message, None, list(recipients), fail_silently=False)
    logger.info("email sent", extra={"path": "send_email_task"})
    return sent
