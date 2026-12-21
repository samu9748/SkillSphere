import logging

from .models import Notification

logger = logging.getLogger(__name__)


def notify(user, title, message="", kind="info", email=False):
    """Create an in-app notification and optionally queue an email."""
    if user is None:
        return None
    note = Notification.objects.create(user=user, title=title, message=message, kind=kind)
    if email and getattr(user, "email", ""):
        from .tasks import send_email_task
        try:
            send_email_task.delay(title, message or title, [user.email])
        except Exception:  # broker down must never break the request
            logger.exception("Could not queue notification email for user %s", user.pk)
    return note
