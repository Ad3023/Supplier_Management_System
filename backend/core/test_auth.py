
import io
from datetime import timedelta
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.contrib.auth.models import Group
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command, CommandError
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient, APITestCase

from .email_verification import MAX_VERIFICATION_ATTEMPTS
from .models import SupplierEmailVerification, SupplierInvitation
from .roles import (
    MAIN_SUPPLIER_ADMIN_ROLE,
    SUPPLIER_ADMIN_ROLE,
    SUPPLIER_STAFF_ROLE,
)

User = get_user_model()


def mock_resend_email(user, code):
    """Send verification messages through Django's in-memory test email backend."""
    mail.send_mail(
        subject="Your Supplier Management verification code",
        message=(
            f"Hello {user.first_name or user.username},\n\n"
            f"Your email verification code is: {code}\n\n"
            "Enter this code in Supplier Management within 10 minutes. "
            "Do not share this code with anyone."
        ),
        from_email="no-reply@example.test",
        recipient_list=[user.email],
        fail_silently=False,
    )


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AuthenticationApiTests(APITestCase):

    def setUp(self):
        super().setUp()
        cache.clear()

        resend_patcher = patch(
            "core.email_verification.send_resend_email",
            side_effect=mock_resend_email,
        )
        resend_patcher.start()
        self.addCleanup(resend_patcher.stop)

    def create_supplier_user(self, username, role=SUPPLIER_STAFF_ROLE, verified=True):
        user = User.objects.create_user(
            username=username,
            email=f"{username}@example.test",
            password="S3cure-Supplier-Passphrase!",
        )
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)

        if verified:
            SupplierEmailVerification.objects.create(
                user=user,
                verified_email=user.email,
                verified_at=timezone.now(),
            )

        return user

    def test_login_rejects_incorrect_password_and_unknown_email(self):
        user = self.create_supplier_user("failed-login")

        for credentials in (
            {"email": user.email, "password": "incorrect-password"},
            {"email": "missing-user@example.test", "password": "any-password"},
        ):
            response = self.client.post(
                "/api/auth/login/",
                credentials,
                format="json",
            )

            self.assertIn(response.status_code, (401, 403))
            self.assertEqual(
                response.data["detail"],
                "Invalid email or password.",
            )

    def csrf_client(self):
        client = APIClient(enforce_csrf_checks=True)
        response = client.get("/api/auth/csrf/")
        self.assertEqual(response.status_code, 200)
        return client, response.json()["csrfToken"]

    def test_csrf_endpoint_returns_token_and_sets_secure_cross_origin_cookie(self):
        client = APIClient(enforce_csrf_checks=True)
        frontend_origin = "https://supplier-management-system-jade.vercel.app"

        with override_settings(
            CSRF_COOKIE_SAMESITE="None",
            CSRF_COOKIE_SECURE=True,
            CORS_ALLOWED_ORIGINS=[frontend_origin],
            CORS_ALLOW_CREDENTIALS=True,
        ):
            response = client.get(
                "/api/auth/csrf/",
                HTTP_ORIGIN=frontend_origin,
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["csrfToken"])
        self.assertEqual(
            response.headers["Access-Control-Allow-Origin"],
            frontend_origin,
        )
        self.assertEqual(
            response.headers["Access-Control-Allow-Credentials"],
            "true",
        )

        csrf_cookie = response.cookies["csrftoken"]
        self.assertEqual(csrf_cookie["samesite"], "None")
        self.assertTrue(csrf_cookie["secure"])

    def test_main_admin_setup_is_idempotent_and_preserves_existing_account(self):
        user = self.create_supplier_user(
            "initial-owner",
            SUPPLIER_ADMIN_ROLE,
        )
        password_hash = user.password
        output = io.StringIO()

        with patch(
            "core.management.commands.create_main_supplier_admin.sys.stdin"
        ) as stdin:
            stdin.isatty.return_value = True

            with patch("builtins.input", return_value="yes"):
                call_command(
                    "create_main_supplier_admin",
                    email=user.email,
                    stdout=output,
                )

        user.refresh_from_db()

        self.assertEqual(
            User.objects.filter(email__iexact=user.email).count(),
            1,
        )
        self.assertEqual(user.password, password_hash)
        self.assertTrue(
            user.groups.filter(name=MAIN_SUPPLIER_ADMIN_ROLE).exists()
        )
        self.assertFalse(
            user.groups.filter(name=SUPPLIER_ADMIN_ROLE).exists()
        )

        with patch(
            "core.management.commands.create_main_supplier_admin.getpass",
            side_effect=AssertionError(
                "Existing accounts must not prompt for a new password."
            ),
        ):
            call_command(
                "create_main_supplier_admin",
                email=user.email,
                stdout=io.StringIO(),
            )

        self.assertEqual(
            User.objects.filter(email__iexact=user.email).count(),
            1,
        )

    def test_setup_command_does_not_promote_existing_account_without_confirmation(self):
        user = self.create_supplier_user("existing-staff")

        with patch(
            "core.management.commands.create_main_supplier_admin.sys.stdin"
        ) as stdin:
            stdin.isatty.return_value = True

            with patch("builtins.input", return_value="no"):
                with self.assertRaises(CommandError):
                    call_command(
                        "create_main_supplier_admin",
                        email=user.email,
                        stdout=io.StringIO(),
                    )

        user.refresh_from_db()

        self.assertTrue(
            user.groups.filter(name=SUPPLIER_STAFF_ROLE).exists()
        )
        self.assertFalse(
            user.groups.filter(name=MAIN_SUPPLIER_ADMIN_ROLE).exists()
        )

    def test_main_admin_setup_prompts_for_new_password_and_reuses_pending_verification(self):
        email = "initial-admin@example.test"
        output = io.StringIO()

        with patch(
            "core.management.commands.create_main_supplier_admin.sys.stdin"
        ) as stdin:
            stdin.isatty.return_value = True

            with patch(
                "core.management.commands.create_main_supplier_admin.getpass",
                side_effect=[
                    "S3cure-Supplier-Passphrase!",
                    "S3cure-Supplier-Passphrase!",
                ],
            ):
                call_command(
                    "create_main_supplier_admin",
                    email=email,
                    stdout=output,
                )

        user = User.objects.get(email=email)

        self.assertTrue(
            user.check_password("S3cure-Supplier-Passphrase!")
        )
        self.assertTrue(
            user.groups.filter(name=MAIN_SUPPLIER_ADMIN_ROLE).exists()
        )
        self.assertFalse(user.supplier_email_verification.verified_at)
        self.assertEqual(len(mail.outbox), 1)

        call_command(
            "create_main_supplier_admin",
            email=email,
            stdout=io.StringIO(),
        )

        self.assertEqual(
            User.objects.filter(email__iexact=email).count(),
            1,
        )
        self.assertEqual(len(mail.outbox), 1)

    def test_setup_command_refuses_to_create_a_second_main_admin(self):
        self.create_supplier_user(
            "existing-main",
            MAIN_SUPPLIER_ADMIN_ROLE,
        )

        with self.assertRaises(CommandError):
            call_command(
                "create_main_supplier_admin",
                email="another-main@example.test",
                stdout=io.StringIO(),
            )

        self.assertFalse(
            User.objects.filter(
                email="another-main@example.test"
            ).exists()
        )

    def test_main_admin_has_supplier_access_but_superuser_is_not_an_inviter_by_default(self):
        main_admin = self.create_supplier_user(
            "main-access",
            MAIN_SUPPLIER_ADMIN_ROLE,
        )
        superuser = User.objects.create_superuser(
            username="django-superuser",
            email="django-superuser@example.test",
            password="S3cure-Supplier-Passphrase!",
        )

        self.client.force_authenticate(user=main_admin)

        self.assertEqual(
            self.client.get("/api/auth/protected/").status_code,
            200,
        )

        current_user = self.client.get("/api/auth/me/").data["user"]
        self.assertEqual(current_user["role"], MAIN_SUPPLIER_ADMIN_ROLE)
        self.assertEqual(
            self.client.get("/api/auth/users/").status_code,
            200,
        )

        self.client.force_authenticate(user=superuser)

        invite_response = self.client.post(
            "/api/auth/invitations/",
            {"email": "not-invited@example.test"},
            format="json",
        )

        self.assertEqual(invite_response.status_code, 403)

    def test_public_supplier_registration_is_disabled(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "public-admin",
                "email": "public@example.test",
                "password": "S3cure-Supplier-Passphrase!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            User.objects.filter(email="public@example.test").exists()
        )

    def test_only_main_admin_can_invite_staff_and_staff_must_verify_email(self):
        staff_user = self.create_supplier_user("staff-cannot-invite")
        legacy_admin = self.create_supplier_user(
            "legacy-admin",
            SUPPLIER_ADMIN_ROLE,
        )
        main_admin = self.create_supplier_user(
            "main-admin",
            MAIN_SUPPLIER_ADMIN_ROLE,
        )
        invitation_data = {
            "email": "invited-staff@example.test",
        }

        self.client.force_authenticate(user=staff_user)

        staff_response = self.client.post(
            "/api/auth/invitations/",
            invitation_data,
            format="json",
        )
        self.assertEqual(staff_response.status_code, 403)

        self.client.force_authenticate(user=legacy_admin)

        legacy_response = self.client.post(
            "/api/auth/invitations/",
            invitation_data,
            format="json",
        )
        self.assertEqual(legacy_response.status_code, 403)

        self.client.force_authenticate(user=main_admin)

        invite_response = self.client.post(
            "/api/auth/invitations/",
            invitation_data,
            format="json",
        )

        self.assertEqual(invite_response.status_code, 202)
        self.assertNotIn("token", invite_response.data)

        invitation = SupplierInvitation.objects.get(
            email=invitation_data["email"]
        )
        self.assertIsNone(invitation.accepted_at)

        token = next(
            line.rsplit("#token=", 1)[1]
            for line in mail.outbox[0].body.splitlines()
            if "#token=" in line
        )

        attempted_role_escalation = self.client.post(
            "/api/auth/invitations/accept/",
            {
                "token": token,
                "username": "attempted-main",
                "password": "S3cure-Supplier-Passphrase!",
                "role": MAIN_SUPPLIER_ADMIN_ROLE,
            },
            format="json",
        )

        self.assertEqual(attempted_role_escalation.status_code, 400)
        self.assertFalse(
            User.objects.filter(
                email=invitation_data["email"]
            ).exists()
        )

        accepted = self.client.post(
            "/api/auth/invitations/accept/",
            {
                "token": token,
                "username": "invited-staff",
                "first_name": "Invited",
                "password": "S3cure-Supplier-Passphrase!",
            },
            format="json",
        )

        self.assertEqual(accepted.status_code, 201)

        new_staff = User.objects.get(
            email=invitation_data["email"]
        )

        self.assertTrue(
            new_staff.groups.filter(name=SUPPLIER_STAFF_ROLE).exists()
        )
        self.assertFalse(
            new_staff.groups.filter(name=MAIN_SUPPLIER_ADMIN_ROLE).exists()
        )
        self.assertFalse(
            new_staff.groups.filter(name=SUPPLIER_ADMIN_ROLE).exists()
        )

        saved_invitation = SupplierInvitation.objects.get(
            pk=invitation.pk
        )
        self.assertIsNotNone(saved_invitation.accepted_at)
        self.assertIsNone(saved_invitation.token_hash)

        verification = SupplierEmailVerification.objects.get(
            user=new_staff
        )

        code = next(
            line.rsplit(": ", 1)[1]
            for line in mail.outbox[1].body.splitlines()
            if line.startswith(
                "Your email verification code is: "
            )
        )

        self.assertTrue(
            check_password(code, verification.token_hash)
        )

        login_before_verification = self.client.post(
            "/api/auth/login/",
            {
                "email": new_staff.email,
                "password": "S3cure-Supplier-Passphrase!",
            },
            format="json",
        )

        self.assertIn(
            login_before_verification.status_code,
            (401, 403),
        )

        verified = self.client.post(
            "/api/auth/email-verification/confirm/",
            {
                "email": new_staff.email,
                "otp": code,
            },
            format="json",
        )

        self.assertEqual(verified.status_code, 200)

        login_response = self.client.post(
            "/api/auth/login/",
            {
                "email": new_staff.email,
                "password": "S3cure-Supplier-Passphrase!",
            },
            format="json",
        )

        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(
            login_response.data["user"]["role"],
            SUPPLIER_STAFF_ROLE,
        )

        replay = self.client.post(
            "/api/auth/invitations/accept/",
            {
                "token": token,
                "username": "replayed-staff",
                "password": "S3cure-Supplier-Passphrase!",
            },
            format="json",
        )

        self.assertEqual(replay.status_code, 400)

    def test_invitation_cannot_assign_main_admin_role_or_change_main_admin(self):
        main_admin = self.create_supplier_user(
            "main-owner",
            MAIN_SUPPLIER_ADMIN_ROLE,
        )
        target_staff = self.create_supplier_user("target-staff")

        self.client.force_authenticate(user=main_admin)

        invalid_invite = self.client.post(
            "/api/auth/invitations/accept/",
            {
                "token": "not-a-valid-invitation",
                "username": "attempted-main",
                "password": "S3cure-Supplier-Passphrase!",
            },
            format="json",
        )

        invalid_invitation_role = self.client.post(
            "/api/auth/invitations/",
            {
                "email": "attempted-main@example.test",
                "role": MAIN_SUPPLIER_ADMIN_ROLE,
            },
            format="json",
        )

        role_escalation = self.client.post(
            f"/api/auth/users/{target_staff.pk}/role/",
            {"role": MAIN_SUPPLIER_ADMIN_ROLE},
            format="json",
        )

        role_change = self.client.post(
            f"/api/auth/users/{main_admin.pk}/role/",
            {"role": SUPPLIER_STAFF_ROLE},
            format="json",
        )

        self.assertEqual(invalid_invite.status_code, 400)
        self.assertEqual(invalid_invitation_role.status_code, 400)

        self.assertFalse(
            SupplierInvitation.objects.filter(
                email="attempted-main@example.test"
            ).exists()
        )

        self.assertEqual(role_escalation.status_code, 400)
        self.assertEqual(role_change.status_code, 400)

        main_admin.refresh_from_db()

        self.assertTrue(
            main_admin.groups.filter(
                name=MAIN_SUPPLIER_ADMIN_ROLE
            ).exists()
        )
        self.assertTrue(
            target_staff.groups.filter(
                name=SUPPLIER_STAFF_ROLE
            ).exists()
        )

    def test_expired_invitation_cannot_create_a_supplier_account(self):
        main_admin = self.create_supplier_user(
            "invitation-owner",
            MAIN_SUPPLIER_ADMIN_ROLE,
        )

        self.client.force_authenticate(user=main_admin)

        email = "expired-invite@example.test"

        response = self.client.post(
            "/api/auth/invitations/",
            {"email": email},
            format="json",
        )

        self.assertEqual(response.status_code, 202)

        token = next(
            line.rsplit("#token=", 1)[1]
            for line in mail.outbox[0].body.splitlines()
            if "#token=" in line
        )

        invitation = SupplierInvitation.objects.get(email=email)
        invitation.expires_at = timezone.now() - timedelta(seconds=1)
        invitation.save(update_fields=("expires_at",))

        acceptance = self.client.post(
            "/api/auth/invitations/accept/",
            {
                "token": token,
                "username": "expired-staff",
                "password": "S3cure-Supplier-Passphrase!",
            },
            format="json",
        )

        self.assertEqual(acceptance.status_code, 400)
        self.assertFalse(
            User.objects.filter(email=email).exists()
        )

    def test_database_rejects_case_insensitive_duplicate_email(self):
        user = self.create_supplier_user("original-email")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(
                    username="duplicate-email",
                    email=user.email.upper(),
                    password="S3cure-Supplier-Passphrase!",
                )

        self.assertEqual(
            User.objects.filter(email__iexact=user.email).count(),
            1,
        )

    def test_login_logout_and_session_protection(self):
        user = self.create_supplier_user("staff-login")
        client, csrf_token = self.csrf_client()

        with override_settings(
            CSRF_TRUSTED_ORIGINS=[
                "https://supplier-management-system-jade.vercel.app"
            ]
        ):
            login_response = client.post(
                "/api/auth/login/",
                {
                    "email": user.email,
                    "password": "S3cure-Supplier-Passphrase!",
                },
                format="json",
                HTTP_X_CSRFTOKEN=csrf_token,
                HTTP_ORIGIN=(
                    "https://supplier-management-system-jade.vercel.app"
                ),
            )

        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(client.get("/api/auth/me/").status_code, 200)

        new_csrf_token = client.get(
            "/api/auth/csrf/"
        ).json()["csrfToken"]

        logout_response = client.post(
            "/api/auth/logout/",
            {},
            format="json",
            HTTP_X_CSRFTOKEN=new_csrf_token,
        )

        self.assertEqual(logout_response.status_code, 200)

        current_user_response = client.get("/api/auth/me/")
        self.assertEqual(current_user_response.status_code, 200)
        self.assertIsNone(current_user_response.data["user"])

    def test_unverified_existing_supplier_cannot_login_and_can_request_verification(self):
        user = self.create_supplier_user(
            "legacy-login",
            verified=False,
        )
        client, csrf_token = self.csrf_client()

        login_response = client.post(
            "/api/auth/login/",
            {
                "email": user.email,
                "password": "S3cure-Supplier-Passphrase!",
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        request_response = client.post(
            "/api/auth/email-verification/request/",
            {"email": user.email},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertIn(login_response.status_code, (401, 403))
        self.assertEqual(request_response.status_code, 202)
        self.assertNotIn("token", request_response.data)
        self.assertEqual(len(mail.outbox), 1)

    def test_verification_code_rejects_invalid_expired_and_locked_attempts(self):
        user = self.create_supplier_user(
            "otp-lockout",
            verified=False,
        )

        self.client.post(
            "/api/auth/email-verification/request/",
            {"email": user.email},
            format="json",
        )

        verification = SupplierEmailVerification.objects.get(user=user)

        code = next(
            line.rsplit(": ", 1)[1]
            for line in mail.outbox[0].body.splitlines()
            if line.startswith(
                "Your email verification code is: "
            )
        )

        incorrect_code = (
            "000000" if code != "000000" else "000001"
        )

        for _ in range(MAX_VERIFICATION_ATTEMPTS):
            response = self.client.post(
                "/api/auth/email-verification/confirm/",
                {
                    "email": user.email,
                    "otp": incorrect_code,
                },
                format="json",
            )

            self.assertEqual(response.status_code, 400)

        verification.refresh_from_db()

        self.assertEqual(
            verification.attempt_count,
            MAX_VERIFICATION_ATTEMPTS,
        )
        self.assertIsNotNone(verification.locked_until)

        locked_response = self.client.post(
            "/api/auth/email-verification/confirm/",
            {
                "email": user.email,
                "otp": code,
            },
            format="json",
        )

        self.assertEqual(locked_response.status_code, 400)
        self.assertFalse(
            user.supplier_email_verification.verified_at
        )

    def test_expired_verification_code_is_rejected(self):
        user = self.create_supplier_user(
            "otp-expired",
            verified=False,
        )

        self.client.post(
            "/api/auth/email-verification/request/",
            {"email": user.email},
            format="json",
        )

        verification = SupplierEmailVerification.objects.get(user=user)

        verification.expires_at = timezone.now() - timedelta(seconds=1)
        verification.save(update_fields=("expires_at",))

        response = self.client.post(
            "/api/auth/email-verification/confirm/",
            {
                "email": user.email,
                "otp": "123456",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        verification.refresh_from_db()
        self.assertEqual(verification.token_hash, "")

    def test_protected_endpoint_and_admin_only_user_list(self):
        self.assertEqual(
            self.client.get("/api/auth/protected/").status_code,
            403,
        )

        staff = self.create_supplier_user("staff-user")
        self.client.force_authenticate(user=staff)

        self.assertEqual(
            self.client.get("/api/auth/protected/").status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/auth/users/").status_code,
            403,
        )

    def test_admin_can_list_users_and_change_a_role(self):
        admin = self.create_supplier_user(
            "admin-user",
            SUPPLIER_ADMIN_ROLE,
        )
        staff = self.create_supplier_user("staff-to-promote")

        self.client.force_authenticate(user=admin)

        list_response = self.client.get("/api/auth/users/")

        role_response = self.client.post(
            f"/api/auth/users/{staff.pk}/role/",
            {"role": SUPPLIER_ADMIN_ROLE},
            format="json",
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 2)
        self.assertEqual(role_response.status_code, 200)
        self.assertEqual(
            role_response.data["role"],
            SUPPLIER_ADMIN_ROLE,
        )

    def test_last_active_admin_cannot_be_demoted(self):
        admin = self.create_supplier_user(
            "only-admin",
            SUPPLIER_ADMIN_ROLE,
        )

        self.client.force_authenticate(user=admin)

        response = self.client.post(
            f"/api/auth/users/{admin.pk}/role/",
            {"role": SUPPLIER_STAFF_ROLE},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        admin.refresh_from_db()

        self.assertTrue(
            admin.groups.filter(name=SUPPLIER_ADMIN_ROLE).exists()
        )

    @override_settings(
        FRONTEND_BASE_URL="http://localhost:5173",
        DEFAULT_FROM_EMAIL="no-reply@example.test",
    )
    def test_password_reset_request_and_confirmation(self):
        user = self.create_supplier_user("reset-user")

        request_response = self.client.post(
            "/api/auth/password-reset/",
            {"email": user.email},
            format="json",
        )

        self.assertEqual(request_response.status_code, 202)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            mail.outbox[0].from_email,
            "no-reply@example.test",
        )
        self.assertEqual(mail.outbox[0].to, [user.email])

        reset_url = next(
            line
            for line in mail.outbox[0].body.splitlines()
            if "/reset-password#" in line
        )

        query = parse_qs(urlparse(reset_url).fragment)

        self.assertEqual(urlparse(reset_url).query, "")

        confirm_response = self.client.post(
            "/api/auth/password-reset/confirm/",
            {
                "uid": query["uid"][0],
                "token": query["token"][0],
                "new_password": "N3w-Secure-Password-For-Supplier!",
            },
            format="json",
        )

        self.assertEqual(confirm_response.status_code, 200)

        user.refresh_from_db()

        self.assertTrue(
            user.check_password(
                "N3w-Secure-Password-For-Supplier!"
            )
        )

        reused_response = self.client.post(
            "/api/auth/password-reset/confirm/",
            {
                "uid": query["uid"][0],
                "token": query["token"][0],
                "new_password": "Another-Secure-Password-For-Supplier!",
            },
            format="json",
        )

        self.assertEqual(reused_response.status_code, 400)

        user.refresh_from_db()

        self.assertTrue(
            user.check_password(
                "N3w-Secure-Password-For-Supplier!"
            )
        )

    @override_settings(FRONTEND_BASE_URL="http://localhost:5173")
    def test_password_reset_response_does_not_confirm_unknown_email(self):
        response = self.client.post(
            "/api/auth/password-reset/",
            {"email": "unknown@example.test"},
            format="json",
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(FRONTEND_BASE_URL="http://localhost:5173")
    def test_password_reset_does_not_send_to_unverified_account(self):
        user = self.create_supplier_user(
            "unverified-reset",
            verified=False,
        )

        response = self.client.post(
            "/api/auth/password-reset/",
            {"email": user.email},
            format="json",
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(mail.outbox), 0)

    def test_password_reset_rejects_invalid_token(self):
        user = self.create_supplier_user("invalid-reset-token")

        response = self.client.post(
            "/api/auth/password-reset/confirm/",
            {
                "uid": urlsafe_base64_encode(force_bytes(user.pk)),
                "token": "invalid-token",
                "new_password": "N3w-Secure-Password-For-Supplier!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        user.refresh_from_db()

        self.assertFalse(
            user.check_password(
                "N3w-Secure-Password-For-Supplier!"
            )
        )

    def test_password_reset_rejects_expired_token(self):
        user = self.create_supplier_user("expired-reset-token")

        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            token = default_token_generator.make_token(user)

            response = self.client.post(
                "/api/auth/password-reset/confirm/",
                {
                    "uid": urlsafe_base64_encode(force_bytes(user.pk)),
                    "token": token,
                    "new_password": "N3w-Secure-Password-For-Supplier!",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 400)

    def test_password_reset_requests_are_rate_limited(self):
        responses = [
            self.client.post(
                "/api/auth/password-reset/",
                {"email": "unknown@example.test"},
                format="json",
            )
            for _ in range(6)
        ]

        self.assertEqual(
            [response.status_code for response in responses[:5]],
            [202] * 5,
        )
        self.assertEqual(responses[5].status_code, 429)

    def test_missing_production_email_configuration_returns_generic_error(self):
        user = self.create_supplier_user("unconfigured-reset")

        with override_settings(
            DEBUG=False,
            EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
            EMAIL_HOST="smtp.gmail.com",
            EMAIL_HOST_USER="",
            EMAIL_HOST_PASSWORD="",
            DEFAULT_FROM_EMAIL="",
        ):
            with patch("core.auth_views.send_mail") as send_mail:
                known_response = self.client.post(
                    "/api/auth/password-reset/",
                    {"email": user.email},
                    format="json",
                )

                unknown_response = self.client.post(
                    "/api/auth/password-reset/",
                    {"email": "unknown@example.test"},
                    format="json",
                )

        self.assertEqual(known_response.status_code, 503)
        self.assertEqual(unknown_response.status_code, 503)
        self.assertEqual(known_response.data, unknown_response.data)
        send_mail.assert_not_called()

    def test_password_reset_mail_failure_does_not_confirm_account_existence(self):
        user = self.create_supplier_user("failed-reset-email")

        with patch(
            "core.auth_views.send_mail",
            side_effect=OSError("SMTP unavailable"),
        ):
            response = self.client.post(
                "/api/auth/password-reset/",
                {"email": user.email},
                format="json",
            )

        unknown_response = self.client.post(
            "/api/auth/password-reset/",
            {"email": "unknown@example.test"},
            format="json",
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data, unknown_response.data)

    def test_password_reset_confirmation_rejects_unverified_account(self):
        user = self.create_supplier_user(
            "unverified-reset-confirm",
            verified=False,
        )

        response = self.client.post(
            "/api/auth/password-reset/confirm/",
            {
                "uid": urlsafe_base64_encode(force_bytes(user.pk)),
                "token": default_token_generator.make_token(user),
                "new_password": "N3w-Secure-Password-For-Supplier!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
