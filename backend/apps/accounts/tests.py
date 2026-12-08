from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.sessions.models import Session
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient, APITestCase

from .models import OwnerStatus, Role, User

AUTH = "/api/v1/auth/"
PASSWORD = "River-Station!1824-Violet"
ACCOUNT = {"email": "Demo.Player@Example.test", "display_name": "  Demo Player  ", "password": PASSWORD}


def post_with_csrf(client, endpoint, body, **headers):
    token = client.get(f"{AUTH}csrf/").json()["csrfToken"]
    return client.post(f"{AUTH}{endpoint}/", body, format="json", HTTP_X_CSRFTOKEN=token, **headers)


class AccountTests(APITestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)

    def test_a01_registration_and_sign_in(self):
        signup = post_with_csrf(self.client, "register", ACCOUNT)
        self.assertEqual(signup.status_code, 201)
        self.assertEqual(signup.json()["display_name"], "Demo Player")
        self.assertEqual(signup.json()["role"], Role.PLAYER)
        self.assertIsNone(signup.json()["owner_status"])
        self.assertNotIn("password", signup.json())
        self.assertEqual(self.client.get(f"{AUTH}me/").status_code, 401)
        user = User.objects.get()
        self.assertEqual(user.email, ACCOUNT["email"].lower())
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)

        old_csrf = self.client.cookies["csrftoken"].value
        login = post_with_csrf(self.client, "login", {"email": ACCOUNT["email"], "password": PASSWORD})
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.cookies["sessionid"]["httponly"])
        self.assertEqual(login.cookies["sessionid"]["samesite"], "Lax")
        self.assertNotEqual(self.client.cookies["csrftoken"].value, old_csrf)
        self.assertEqual(self.client.get(f"{AUTH}me/").json(), signup.json())
        self.assertIn("no-store", self.client.get(f"{AUTH}me/").headers["Cache-Control"])

    def test_a02_duplicate_normalized_email(self):
        self.assertEqual(post_with_csrf(self.client, "register", ACCOUNT).status_code, 201)
        response = post_with_csrf(self.client, "register", {**ACCOUNT, "email": ACCOUNT["email"].swapcase()})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "EMAIL_EXISTS")
        self.assertEqual(User.objects.count(), 1)

    def test_a03_admin_and_privileged_fields_are_rejected(self):
        for fields in (
            {"role": "ADMIN"},
            {"owner_status": "APPROVED"},
            {"is_staff": True},
            {"is_superuser": True},
        ):
            with self.subTest(fields=fields):
                response = post_with_csrf(self.client, "register", {**ACCOUNT, **fields})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertFalse(User.objects.exists())

    def test_pending_owner_and_trusted_admin(self):
        response = post_with_csrf(self.client, "register", {**ACCOUNT, "role": Role.OWNER})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["role"], Role.OWNER)
        self.assertEqual(response.json()["owner_status"], OwnerStatus.PENDING)
        self.assertEqual(User.objects.get().owner_status, OwnerStatus.PENDING)
        admin = User.objects.create_superuser("admin@example.test", PASSWORD, display_name="Admin")
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        response = post_with_csrf(self.client, "login", {"email": admin.email, "password": PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(f"{AUTH}me/").json()["role"], Role.ADMIN)

    @override_settings(ISOLATED_DEMO=True)
    def test_public_demo_blocks_signup_admin_login_and_old_admin_sessions(self):
        admin = User.objects.create_superuser("admin@example.test", PASSWORD, display_name="Admin")
        player = User.objects.create_user("player@example.test", PASSWORD, display_name="Player")
        self.assertEqual(post_with_csrf(self.client, "register", ACCOUNT).status_code, 403)
        response = post_with_csrf(self.client, "login", {"email": admin.email, "password": PASSWORD})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("sessionid", self.client.cookies)

        stale = APIClient(enforce_csrf_checks=True)
        stale.force_login(admin)
        for path in ("auth/me/", "admin/overview/", "admin/analytics/", "admin/users/"):
            with self.subTest(path=path):
                self.assertEqual(stale.get(f"/api/v1/{path}").status_code, 401)

        response = post_with_csrf(self.client, "login", {"email": player.email, "password": PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(f"{AUTH}me/").json()["role"], Role.PLAYER)
        self.assertEqual(self.client.get("/api/v1/admin/overview/").status_code, 403)

    def test_database_rejects_role_escalation_via_staff_flag(self):
        user = User.objects.create_user("player@example.test", PASSWORD, display_name="Player")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=user.pk).update(is_staff=True)
        user.refresh_from_db()
        self.assertFalse(user.is_staff)

    def test_database_rejects_owner_without_verification_state(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("owner@example.test", PASSWORD, display_name="Owner", role=Role.OWNER)

    def test_password_and_name_validation(self):
        response = post_with_csrf(
            self.client, "register", {**ACCOUNT, "display_name": " ", "password": "123"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("display_name", response.json()["error"]["fields"])
        response = post_with_csrf(self.client, "register", {**ACCOUNT, "password": "123456789012"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json()["error"]["fields"])
        self.assertFalse(User.objects.exists())

    def test_anonymous_unsafe_requests_require_csrf_and_same_origin(self):
        for route in ("register", "login", "logout"):
            with self.subTest(route=route):
                response = self.client.post(f"{AUTH}{route}/", {}, format="json")
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        response = post_with_csrf(
            self.client, "register", ACCOUNT, HTTP_ORIGIN="https://untrusted.example.test"
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        self.assertFalse(User.objects.exists())

    def test_active_session_cannot_register_or_log_in_as_another_account(self):
        user = User.objects.create_user(ACCOUNT["email"], PASSWORD, display_name="Demo Player")
        self.client.force_login(user)
        for endpoint in ("register", "login"):
            response = post_with_csrf(self.client, endpoint, ACCOUNT)
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["error"]["code"], "FORBIDDEN")

    def test_logout_invalidates_session_and_requires_current_csrf(self):
        post_with_csrf(self.client, "register", ACCOUNT)
        old_token = self.client.get(f"{AUTH}csrf/").json()["csrfToken"]
        post_with_csrf(self.client, "login", {"email": ACCOUNT["email"], "password": PASSWORD})
        stale_logout = self.client.post(f"{AUTH}logout/", {}, format="json", HTTP_X_CSRFTOKEN=old_token)
        self.assertEqual(stale_logout.status_code, 403)
        session_key = self.client.cookies["sessionid"].value
        self.assertTrue(Session.objects.filter(session_key=session_key).exists())
        self.assertEqual(post_with_csrf(self.client, "logout", {}).status_code, 204)
        self.assertFalse(Session.objects.filter(session_key=session_key).exists())
        self.assertEqual(self.client.get(f"{AUTH}me/").status_code, 401)
        self.assertEqual(post_with_csrf(self.client, "logout", {}).status_code, 401)

    def test_generic_invalid_credentials_and_shared_throttle(self):
        user = User.objects.create_user(ACCOUNT["email"], PASSWORD, display_name="Demo Player")
        user.is_active = False
        user.save(update_fields=["is_active"])
        credentials = {"email": ACCOUNT["email"], "password": PASSWORD}
        for _ in range(10):
            response = post_with_csrf(APIClient(enforce_csrf_checks=True), "login", credentials)
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["error"]["code"], "INVALID_CREDENTIALS")
        response = post_with_csrf(self.client, "login", credentials)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["error"]["code"], "RATE_LIMITED")
        self.assertGreater(int(response.headers["Retry-After"]), 0)


class RegistrationConcurrencyTest(TransactionTestCase):
    def test_concurrent_duplicate_registration_has_one_winner(self):
        self.assertEqual(connection.vendor, "postgresql")
        ready = Barrier(2, timeout=10)

        def register(email):
            close_old_connections()
            try:
                client = APIClient(enforce_csrf_checks=True)
                ready.wait()
                return post_with_csrf(client, "register", {**ACCOUNT, "email": email}).status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(register, (ACCOUNT["email"], ACCOUNT["email"].swapcase())))
        self.assertCountEqual(statuses, [201, 409])
        self.assertEqual(User.objects.count(), 1)
