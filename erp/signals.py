from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from core.notifications import notify
from courses.models import Enrollment

from .models import JobApplication, Payment, Placement


@receiver(pre_save, sender=JobApplication)
def _remember_status(sender, instance, **kwargs):
    instance._old_status = (
        sender.objects.filter(pk=instance.pk).values_list("status", flat=True).first() if instance.pk else None
    )


@receiver(post_save, sender=JobApplication)
def _application_changed(sender, instance, created, raw=False, **kwargs):
    if raw or created:
        return
    if instance.status == getattr(instance, "_old_status", None):
        return
    job = instance.job
    notify(instance.student.user, "Application update",
           f"Your application for {job.title} at {job.company.name} is now: {instance.get_status_display()}.",
           kind="success" if instance.status in ("selected", "shortlisted") else "info", email=True)
    if instance.status == "selected":
        Placement.objects.get_or_create(
            application=instance,
            defaults={"student": instance.student, "company": job.company, "job": job, "role_title": job.title},
        )


@receiver(post_save, sender=Payment)
def _payment_recorded(sender, instance, created, raw=False, **kwargs):
    if created and not raw and instance.status == "completed":
        notify(instance.student.user, "Payment received",
               f"We received {instance.amount} for {instance.course.course_name}. Receipt {instance.receipt_no}.",
               kind="success", email=True)


@receiver(post_save, sender=Enrollment)
def _enrolled(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        notify(instance.student.user, "Enrollment confirmed",
               f"You are enrolled in {instance.course.course_name}.", kind="success")
        trainer = instance.course.trainer
        if trainer and trainer.user_id:
            notify(trainer.user, "New student enrolled",
                   f"{instance.student.full_name} enrolled in {instance.course.course_name}.")
