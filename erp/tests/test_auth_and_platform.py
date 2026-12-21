from unittest.mock import patch

from django.core import mail
from rest_framework.throttling import ScopedRateThrottle

from .base import PW, ERPTestCase, User


class AuthTests(ERPTestCase):
    def login(self, **payload):
        return self.client.post(self.u("v1_login"), payload, format="json")

    def test_login_with_email_returns_tokens_and_profile(self):
        r = self.login(email="student1@example.com", password=PW)
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)
        self.assertEqual(r.data["user"]["role"], "student")
        self.assertEqual(r.data["user"]["student_id"], self.student.id)

    def test_login_with_username_still_works(self):
        self.assertEqual(self.login(username="trainer1", password=PW).status_code, 200)

    def test_wrong_password_and_missing_identifier(self):
        self.assertEqual(self.login(email="student1@example.com", password="bad").status_code, 401)
        self.assertEqual(self.login(password=PW).status_code, 400)

    def test_unverified_user_cannot_login(self):
        User.objects.create_user("pending", "pending@example.com", PW, role="student", is_active=False)
        self.assertEqual(self.login(email="pending@example.com", password=PW).status_code, 401)

    def test_refresh_rotates_and_logout_blacklists(self):
        tokens = self.login(email="student1@example.com", password=PW).data
        r = self.client.post(self.u("v1_refresh"), {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertNotEqual(r.data["refresh"], tokens["refresh"])
        # the old refresh token was blacklisted by rotation
        again = self.client.post(self.u("v1_refresh"), {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(again.status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + r.data["access"])
        out = self.client.post(self.u("v1_logout"), {"refresh": r.data["refresh"]}, format="json")
        self.assertEqual(out.status_code, 204)
        self.client.credentials()
        self.assertEqual(
            self.client.post(self.u("v1_refresh"), {"refresh": r.data["refresh"]}, format="json").status_code, 401)

    def test_jwt_protects_endpoints(self):
        self.assertEqual(self.client.get(self.u("student-list")).status_code, 401)
        tokens = self.login(email="admin1@example.com", password=PW).data
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])
        self.assertEqual(self.client.get(self.u("student-list")).status_code, 200)
        self.assertEqual(self.client.get(self.u("v1_me")).data["role"], "admin")

    def test_register_student_and_verify_flow(self):
        payload = {"role": "student", "full_name": "New Student", "email": "new@example.com", "phone": "9998887776",
                   "password": PW, "gender": "Male", "date_of_birth": "2001-02-03", "address": "Nashik",
                   "qualification": "BCA"}
        r = self.client.post(self.u("v1_register"), payload, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        user = User.objects.get(email="new@example.com")
        self.assertFalse(user.is_active)
        self.assertTrue(user.student_profile.student_id.startswith("ST"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.client.post(self.u("v1_register"), payload, format="json").status_code, 400)

    def test_register_validations(self):
        base = {"role": "trainer", "full_name": "T", "email": "t@example.com", "phone": "123",
                "password": "short", "gender": "Male", "address": "x", "qualification": "y"}
        r = self.client.post(self.u("v1_register"), base, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("phone", r.data)
        base.update(phone="9998887776", password=PW)
        r = self.client.post(self.u("v1_register"), base, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("specialization", r.data)

    def test_change_password(self):
        c = self.as_user(self.student.user)
        self.assertEqual(c.post(self.u("v1_change_password"), {"old_password": "nope", "new_password": "An0ther!Pass2027"}, format="json").status_code, 400)
        self.assertEqual(c.post(self.u("v1_change_password"), {"old_password": PW, "new_password": "123"}, format="json").status_code, 400)
        self.assertEqual(c.post(self.u("v1_change_password"), {"old_password": PW, "new_password": "An0ther!Pass2027"}, format="json").status_code, 200)
        self.student.user.refresh_from_db()
        self.assertTrue(self.student.user.check_password("An0ther!Pass2027"))

    def test_login_throttled(self):
        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"auth": "3/min"}):
            codes = [self.login(email="student1@example.com", password="bad").status_code for _ in range(5)]
        self.assertEqual(codes[:3], [401, 401, 401])
        self.assertEqual(codes[3], 429)


class PlatformTests(ERPTestCase):
    def test_openapi_schema_and_docs(self):
        r = self.client.get("/api/schema/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"/api/v1/students/", r.content)
        self.assertEqual(self.client.get("/api/docs/").status_code, 200)

    def test_unknown_api_version_is_rejected(self):
        self.as_user(self.admin)
        self.assertEqual(self.client.get("/api/v2/students/").status_code, 404)

    def test_request_id_header_and_cors(self):
        r = self.client.get("/api/v1/students/", HTTP_X_REQUEST_ID="abc123", HTTP_ORIGIN="http://localhost:5173")
        self.assertEqual(r["X-Request-ID"], "abc123")
        self.assertEqual(r["Access-Control-Allow-Origin"], "http://localhost:5173")
        r2 = self.client.get("/api/v1/students/", HTTP_ORIGIN="http://evil.example")
        self.assertNotIn("Access-Control-Allow-Origin", r2)

    def test_legacy_course_api_unchanged(self):
        self.as_user(self.student.user)
        r = self.client.get("/api/courses/")
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.data, list)

    def test_integrity_errors_become_409_not_500(self):
        from rest_framework.test import APIRequestFactory
        from django.db import IntegrityError
        from core.exceptions import api_exception_handler
        resp = api_exception_handler(IntegrityError("x"), {})
        self.assertEqual(resp.status_code, 409)
