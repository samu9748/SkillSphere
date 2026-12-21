"""Audit trail + cache invalidation signals (tasks 48, 53, 159)."""
import json
import logging

from django.apps import apps
from django.conf import settings
from django.db.models.signals import post_delete, post_save, pre_save

from .cache import invalidate_stats
from .context import get_current_user, get_request_id

logger = logging.getLogger(__name__)
SKIP_FIELDS = {"updated_at", "password"}


def _snapshot(instance):
    data = {}
    for field in instance._meta.concrete_fields:
        if field.name in SKIP_FIELDS:
            continue
        data[field.name] = str(getattr(instance, field.attname, None))
    return data


def _write_log(action, instance, changes):
    from .models import AuditLog
    try:
        AuditLog.objects.create(
            user=get_current_user(),
            action=action,
            model_label=instance._meta.label,
            object_id=str(instance.pk),
            object_repr=str(instance)[:255],
            changes=json.loads(json.dumps(changes, default=str)),
            request_id=get_request_id()[:64],
        )
    except Exception:  # auditing must never break a business operation
        logger.exception("Audit log write failed for %s", instance._meta.label)


def _audit_pre_save(sender, instance, **kwargs):
    instance._audit_old = None
    if instance.pk:
        manager = getattr(sender, "all_objects", sender._base_manager)
        old = manager.filter(pk=instance.pk).first()
        if old is not None:
            instance._audit_old = _snapshot(old)


def _audit_post_save(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    if created:
        _write_log("create", instance, _snapshot(instance))
        return
    old = getattr(instance, "_audit_old", None) or {}
    new = _snapshot(instance)
    changes = {k: [old.get(k), v] for k, v in new.items() if old.get(k) != v}
    if not changes:
        return
    action = "update"
    if "is_deleted" in changes:
        action = "delete" if getattr(instance, "is_deleted", False) else "restore"
    _write_log(action, instance, changes)


def _audit_post_delete(sender, instance, **kwargs):
    _write_log("hard_delete", instance, {})


def connect_audit_signals():
    for label in getattr(settings, "AUDIT_MODELS", []):
        model = apps.get_model(label)
        uid = f"audit-{label}"
        pre_save.connect(_audit_pre_save, sender=model, dispatch_uid=uid + "-pre")
        post_save.connect(_audit_post_save, sender=model, dispatch_uid=uid + "-post")
        post_delete.connect(_audit_post_delete, sender=model, dispatch_uid=uid + "-del")


def _bump(sender, **kwargs):
    invalidate_stats()


def connect_cache_signals():
    for label in getattr(settings, "STATS_CACHE_MODELS", []):
        model = apps.get_model(label)
        post_save.connect(_bump, sender=model, dispatch_uid=f"cache-{label}-save")
        post_delete.connect(_bump, sender=model, dispatch_uid=f"cache-{label}-del")
