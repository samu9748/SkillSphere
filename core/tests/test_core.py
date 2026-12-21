import json
import logging
from datetime import date

from django.core.cache import cache
from django.test import RequestFactory, TestCase

from core.cache import cached_stats, invalidate_stats, stats_version
from core.middleware import RequestContextMiddleware
from core.models import AuditLog
from core.notifications import notify
from core.jsonlog import JsonFormatter
from erp.models import Company, Batch
from erp.tests.base import make_student, make_trainer
from courses.models import Course


class SoftDeleteTests(TestCase):
    def test_instance_and_queryset_delete_are_soft(self):
        a, b, c = (Company.objects.create(name=n) for n in "ABC")
        a.delete()
        Company.objects.filter(name="B").delete()
        self.assertEqual(list(Company.objects.values_list("name", flat=True)), ["C"])
        self.assertEqual(Company.all_objects.count(), 3)
        self.assertIsNotNone(Company.all_objects.get(name="A").deleted_at)

    def test_restore_and_hard_delete(self):
        a = Company.objects.create(name="A")
        a.delete()
        Company.all_objects.get(pk=a.pk).restore()
        self.assertEqual(Company.objects.count(), 1)
        Company.objects.get(pk=a.pk).hard_delete()
        self.assertEqual(Company.all_objects.count(), 0)

    def test_unique_constraint_ignores_deleted_rows(self):
        a = Company.objects.create(name="Dup")
        a.delete()
        Company.objects.create(name="Dup")  # allowed: old row is soft-deleted
        self.assertEqual(Company.all_objects.filter(name="Dup").count(), 2)


class AuditTests(TestCase):
    def test_create_update_delete_restore_logged(self):
        c = Company.objects.create(name="Audit Co")
        c.industry = "Finance"
        c.save()
        c.delete()
        Company.all_objects.get(pk=c.pk).restore()
        actions = list(AuditLog.objects.filter(model_label="erp.Company").order_by("id").values_list("action", flat=True))
        self.assertEqual(actions, ["create", "update", "delete", "restore"])

    def test_noop_save_is_not_logged_and_unaudited_models_ignored(self):
        c = Company.objects.create(name="Same")
        before = AuditLog.objects.count()
        c.save()
        self.assertEqual(AuditLog.objects.count(), before)
        from core.models import Notification
        from django.contrib.auth import get_user_model
        u = get_user_model().objects.create_user("zz", "zz@example.com", "x")
        Notification.objects.create(user=u, title="t")
        self.assertFalse(AuditLog.objects.filter(model_label="core.Notification").exists())

    def test_existing_models_are_audited(self):
        s = make_student("auditee", with_user=False)
        s.phone = "9111122222"
        s.save()
        self.assertEqual(AuditLog.objects.filter(model_label="students.Student", object_id=str(s.pk)).count(), 2)


class CacheTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_value_cached_until_version_bumped(self):
        calls = []
        build = lambda: calls.append(1) or {"n": len(calls)}
        self.assertEqual(cached_stats("x", build), {"n": 1})
        self.assertEqual(cached_stats("x", build), {"n": 1})
        v = stats_version()
        invalidate_stats()
        self.assertEqual(stats_version(), v + 1)
        self.assertEqual(cached_stats("x", build), {"n": 2})

    def test_model_changes_invalidate(self):
        v = stats_version()
        make_student("cachey", with_user=False)
        self.assertGreater(stats_version(), v)


class MiddlewareAndLoggingTests(TestCase):
    def test_request_id_generated_and_logged(self):
        seen = {}

        def view(request):
            from django.http import HttpResponse
            from core.context import get_request_id
            seen["rid"] = get_request_id()
            return HttpResponse("ok")

        mw = RequestContextMiddleware(view)
        with self.assertLogs("skillsphere.request", level="INFO") as logs:
            resp = mw(RequestFactory().get("/x/?a=1"))
        self.assertEqual(resp["X-Request-ID"], seen["rid"])
        rec = logs.records[0]
        self.assertEqual((rec.method, rec.path, rec.status), ("GET", "/x/?a=1", 200))

    def test_json_formatter(self):
        rec = logging.LogRecord("n", logging.WARNING, __file__, 1, "hello %s", ("w",), None)
        data = json.loads(JsonFormatter().format(rec))
        self.assertEqual((data["message"], data["level"]), ("hello w", "WARNING"))

    def test_exception_is_logged(self):
        mw = RequestContextMiddleware(lambda r: None)
        with self.assertLogs("skillsphere.request", level="ERROR"):
            mw.process_exception(RequestFactory().get("/boom/"), ValueError("x"))


class NotificationServiceTests(TestCase):
    def test_notify_handles_none_user_and_email(self):
        from django.core import mail
        self.assertIsNone(notify(None, "x"))
        student = make_student("mailme")
        notify(student.user, "Hi", "body", email=True)
        self.assertEqual(student.user.notifications.count(), 1)
        self.assertEqual(mail.outbox[0].to, [student.email])

    def test_broken_email_backend_does_not_break_notify(self):
        from unittest.mock import patch
        student = make_student("mailme2")
        with patch("core.tasks.send_email_task.delay", side_effect=RuntimeError("broker down")):
            note = notify(student.user, "Hi", "body", email=True)
        self.assertIsNotNone(note)


class TaskRetryTests(TestCase):
    def test_email_task_retries_transient_errors(self):
        from core.tasks import send_email_task
        self.assertEqual(send_email_task.max_retries, 3)
        self.assertIn(ConnectionError, send_email_task.autoretry_for)
