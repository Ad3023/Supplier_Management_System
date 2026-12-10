from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.contrib.auth.models import Group
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from unittest.mock import patch

from .models import BusinessBuyer, SupplierProfile
from .roles import SUPPLIER_ADMIN_ROLE, SUPPLIER_STAFF_ROLE

User = get_user_model()


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class Phase5ApiTests(APITestCase):
    def setUp(self):
        admin_group, _ = Group.objects.get_or_create(name=SUPPLIER_ADMIN_ROLE)
        staff_group, _ = Group.objects.get_or_create(name=SUPPLIER_STAFF_ROLE)
        self.admin = User.objects.create_user(
            username="phase5-admin",
            password="Secure-Admin-Test-Passphrase!",
        )
        self.admin.groups.add(admin_group)
        self.staff = User.objects.create_user(
            username="phase5-staff",
            password="Secure-Staff-Test-Passphrase!",
        )
        self.staff.groups.add(staff_group)
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=self.staff)

    def create_buyer(self, company_name):
        return BusinessBuyer.objects.create(
            company_name=company_name,
            contact_name="Procurement Contact",
            email=f"{company_name.lower().replace(' ', '.')}@example.test",
        )

    def approve_buyer(self, buyer):
        response = self.admin_client.post(
            f"/api/business-buyers/{buyer.pk}/review/",
            {"status": BusinessBuyer.Status.APPROVED},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        return response.data["api_key"]

    def test_supplier_profile_is_singleton_and_staff_can_read_only(self):
        endpoint = "/api/supplier-profile/"
        self.assertIsNone(self.admin_client.get(endpoint).data["profile"])
        profile_data = {
            "legal_name": "Northstar Wholesale Ltd",
            "display_name": "Northstar",
            "email": "office@example.test",
            "currency": "ETB",
        }

        created = self.admin_client.put(endpoint, profile_data, format="json")
        updated = self.admin_client.put(
            endpoint,
            {**profile_data, "display_name": "Northstar Trading"},
            format="json",
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(SupplierProfile.objects.count(), 1)
        self.assertEqual(updated.data["profile"]["display_name"], "Northstar Trading")
        self.assertEqual(self.staff_client.get(endpoint).status_code, 200)
        self.assertEqual(
            self.staff_client.patch(endpoint, {"city": "Addis Ababa"}, format="json").status_code,
            403,
        )

    def test_supplier_profile_write_accepts_csrf_protected_session(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.admin)
        csrf = client.get("/api/auth/csrf/")
        self.assertEqual(csrf.status_code, 200)

        payload = {
            "legal_name": "Northstar Wholesale Ltd",
            "email": "office@example.test",
            "currency": "ETB",
        }
        missing_token = client.put(
            "/api/supplier-profile/",
            payload,
            format="json",
        )
        self.assertEqual(missing_token.status_code, 403)

        saved = client.put(
            "/api/supplier-profile/",
            payload,
            format="json",
            HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
        )
        self.assertEqual(saved.status_code, 201, saved.data)
        self.assertEqual(saved.data["profile"]["legal_name"], payload["legal_name"])

    def test_public_buyer_registration_creates_pending_record(self):
        payload = {
            "company_name": "Independent Buyer PLC",
            "contact_name": "Buyer Contact",
            "email": "buyer@example.test",
            "phone": "+251911000000",
            "city": "Addis Ababa",
            "country": "Ethiopia",
            "address": "",
            "password": "Buyer-Registration-Test-Passphrase!2026",
            "password_confirm": "Buyer-Registration-Test-Passphrase!2026",
        }

        with patch("core.buyer_registration._generate_otp", return_value="123456"), patch(
            "core.buyer_registration._send_buyer_registration_otp"
        ):
            started = self.client.post(
                "/api/business-buyers/register/",
                payload,
                format="json",
            )
            self.assertEqual(started.status_code, 200, started.data)
            self.assertFalse(BusinessBuyer.objects.filter(email=payload["email"]).exists())

            verified = self.client.post(
                "/api/business-buyers/verify-email/",
                {"email": payload["email"], "otp": "123456"},
                format="json",
            )
            self.assertEqual(verified.status_code, 201, verified.data)

        buyer = BusinessBuyer.objects.get(email=payload["email"])
        self.assertEqual(buyer.status, BusinessBuyer.Status.PENDING)
        self.assertEqual(buyer.api_key_hash, "")
        self.assertEqual(buyer.phone, "+251911000000")
        self.assertEqual(buyer.city, "Addis Ababa")
        self.assertEqual(buyer.country, "Ethiopia")
        self.assertEqual(buyer.address, "")
        self.assertEqual(buyer.registration_number, "")
        self.assertEqual(buyer.tax_id, "")
        self.assertEqual(buyer.website, "")
        self.assertEqual(buyer.api_base_url, "")
        self.assertIsNotNone(buyer.user)
        self.assertTrue(
            check_password(payload["password"], buyer.user.password)
        )

        visible_to_admin = self.admin_client.get("/api/business-buyers/")
        self.assertEqual(visible_to_admin.status_code, 200)
        self.assertIn(buyer.pk, [row["id"] for row in visible_to_admin.data["results"]])

        approved = self.admin_client.post(
            f"/api/business-buyers/{buyer.pk}/review/",
            {"status": BusinessBuyer.Status.APPROVED},
            format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        buyer.refresh_from_db()
        self.assertEqual(buyer.status, BusinessBuyer.Status.APPROVED)
        self.assertEqual(buyer.activation_token_hash, "")

    def test_public_buyer_registration_requires_all_six_application_fields(self):
        required_fields = (
            "company_name",
            "contact_name",
            "email",
            "phone",
            "city",
            "country",
        )
        payload = {
            "company_name": "Required Fields Buyer PLC",
            "contact_name": "Buyer Contact",
            "email": "required-fields@example.test",
            "phone": "+251911000000",
            "city": "Addis Ababa",
            "country": "Ethiopia",
            "address": "",
        }

        for field in required_fields:
            with self.subTest(field=field):
                response = self.client.post(
                    "/api/business-buyers/register/",
                    {key: value for key, value in payload.items() if key != field},
                    format="json",
                )
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data)

        self.assertFalse(
            BusinessBuyer.objects.filter(email="required-fields@example.test").exists()
        )

    def test_public_buyer_registration_rejects_duplicate_email_case_insensitively(self):
        payload = {
            "company_name": "Unique Buyer PLC",
            "contact_name": "Buyer Contact",
            "email": "duplicate-buyer@example.test",
            "phone": "+251911000000",
            "city": "Addis Ababa",
            "country": "Ethiopia",
            "address": "",
            "password": "Buyer-Registration-Test-Passphrase!2026",
            "password_confirm": "Buyer-Registration-Test-Passphrase!2026",
        }

        with patch("core.buyer_registration._generate_otp", return_value="123456"), patch(
            "core.buyer_registration._send_buyer_registration_otp"
        ):
            created = self.client.post(
                "/api/business-buyers/register/",
                payload,
                format="json",
            )
            self.assertEqual(created.status_code, 200, created.data)

            verified = self.client.post(
                "/api/business-buyers/verify-email/",
                {"email": payload["email"], "otp": "123456"},
                format="json",
            )
            self.assertEqual(verified.status_code, 201, verified.data)

            duplicate = self.client.post(
                "/api/business-buyers/register/",
                {**payload, "email": payload["email"].upper()},
                format="json",
            )

        self.assertEqual(duplicate.status_code, 400, duplicate.data)
        self.assertIn("email", duplicate.data)
        self.assertEqual(
            BusinessBuyer.objects.filter(email__iexact=payload["email"]).count(),
            1,
        )

    def test_existing_buyer_application_details_remain_available_to_admins(self):
        buyer = BusinessBuyer.objects.create(
            company_name="Established Buyer PLC",
            registration_number="REG-12345",
            tax_id="TIN-67890",
            contact_name="Procurement Contact",
            email="established-buyer@example.test",
            website="https://buyer.example.test",
            api_base_url="https://buyer.example.test/api",
        )

        detail = self.admin_client.get(f"/api/business-buyers/{buyer.pk}/")

        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["registration_number"], "REG-12345")
        self.assertEqual(detail.data["tax_id"], "TIN-67890")
        self.assertEqual(detail.data["website"], "https://buyer.example.test")
        self.assertEqual(detail.data["api_base_url"], "https://buyer.example.test/api")
        buyer.refresh_from_db()
        self.assertEqual(buyer.registration_number, "REG-12345")
        self.assertEqual(buyer.tax_id, "TIN-67890")

    def test_buyer_registration_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        response = client.post(
            "/api/business-buyers/register/",
            {
                "company_name": "CSRF Buyer PLC",
                "contact_name": "Contact",
                "email": "csrf-buyer@example.test",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_review_issues_hashed_independent_keys_and_rotation_revokes_old_key(self):
        first = self.create_buyer("First Buyer")
        second = self.create_buyer("Second Buyer")
        first_key = self.approve_buyer(first)
        second_key = self.approve_buyer(second)
        first.refresh_from_db()
        second.refresh_from_db()

        self.assertNotEqual(first_key, second_key)
        self.assertTrue(check_password(first_key, first.api_key_hash))
        self.assertNotIn(first_key, first.api_key_hash)

        client = APIClient()
        client.credentials(HTTP_X_BUYER_API_KEY=first_key)
        first_identity = client.get("/api/buyer-integration/me/", secure=True)
        self.assertEqual(first_identity.status_code, 200, first_identity.data)
        self.assertEqual(first_identity.data["buyer_id"], first.pk)

        client.credentials(HTTP_X_BUYER_API_KEY=second_key)
        second_identity = client.get("/api/buyer-integration/me/", secure=True)
        self.assertEqual(second_identity.status_code, 200)
        self.assertEqual(second_identity.data["buyer_id"], second.pk)

        rotated = self.admin_client.post(
            f"/api/business-buyers/{first.pk}/rotate-api-key/",
            {},
            format="json",
        )
        self.assertEqual(rotated.status_code, 200)
        client.credentials(HTTP_X_BUYER_API_KEY=first_key)
        self.assertEqual(client.get("/api/buyer-integration/me/", secure=True).status_code, 401)
        client.credentials(HTTP_X_BUYER_API_KEY=rotated.data["api_key"])
        self.assertEqual(client.get("/api/buyer-integration/me/", secure=True).status_code, 200)

    def test_pending_buyer_cannot_authenticate_and_staff_cannot_review(self):
        buyer = self.create_buyer("Pending Buyer")
        self.assertEqual(
            self.staff_client.post(
                f"/api/business-buyers/{buyer.pk}/review/",
                {"status": BusinessBuyer.Status.APPROVED},
                format="json",
            ).status_code,
            403,
        )
        response = self.client.get("/api/buyer-integration/me/", secure=True)
        self.assertEqual(response.status_code, 401)

    def test_suspension_revokes_key_and_reactivation_issues_a_new_key(self):
        buyer = self.create_buyer("Lifecycle Buyer")
        original_key = self.approve_buyer(buyer)
        suspended = self.admin_client.post(
            f"/api/business-buyers/{buyer.pk}/review/",
            {"status": BusinessBuyer.Status.SUSPENDED},
            format="json",
        )
        self.assertEqual(suspended.status_code, 200)
        self.assertIsNone(suspended.data["api_key"])

        client = APIClient()
        client.credentials(HTTP_X_BUYER_API_KEY=original_key)
        self.assertEqual(client.get("/api/buyer-integration/me/", secure=True).status_code, 401)

        reactivated = self.admin_client.post(
            f"/api/business-buyers/{buyer.pk}/review/",
            {"status": BusinessBuyer.Status.APPROVED},
            format="json",
        )
        self.assertEqual(reactivated.status_code, 200)
        self.assertNotEqual(reactivated.data["api_key"], original_key)
        client.credentials(HTTP_X_BUYER_API_KEY=reactivated.data["api_key"])
        self.assertEqual(client.get("/api/buyer-integration/me/", secure=True).status_code, 200)

    @override_settings(DEBUG=False)
    def test_buyer_api_credentials_are_rejected_over_http(self):
        buyer = self.create_buyer("HTTPS Buyer")
        key = self.approve_buyer(buyer)
        client = APIClient()
        client.credentials(HTTP_X_BUYER_API_KEY=key)

        insecure = client.get("/api/buyer-integration/me/")
        secure = client.get("/api/buyer-integration/me/", secure=True)

        self.assertEqual(insecure.status_code, 401)
        self.assertEqual(secure.status_code, 200)

    def test_search_and_status_filters_are_applied(self):
        self.create_buyer("Alpha Buyer")
        approved = self.create_buyer("Beta Buyer")
        self.approve_buyer(approved)

        response = self.admin_client.get(
            "/api/business-buyers/?status=approved&search=Beta"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["company_name"], "Beta Buyer")

    def test_admin_can_delete_buyer_and_linked_account(self):
        buyer_user = User.objects.create_user(
            username="delete-buyer-account",
            email="delete-buyer@example.test",
            password="Secure-Buyer-Delete-Passphrase!",
        )
        buyer = BusinessBuyer.objects.create(
            company_name="Delete Buyer PLC",
            contact_name="Delete Contact",
            email=buyer_user.email,
            user=buyer_user,
        )

        response = self.admin_client.delete(
            f"/api/business-buyers/{buyer.pk}/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(BusinessBuyer.objects.filter(pk=buyer.pk).exists())
        self.assertFalse(User.objects.filter(pk=buyer_user.pk).exists())

    def test_admin_cannot_delete_buyer_with_orders(self):
        from decimal import Decimal
        from .models import WholesaleOrder

        buyer = self.create_buyer("Buyer With Orders")
        order = WholesaleOrder.objects.create(
            buyer=buyer,
            buyer_company_name=buyer.company_name,
            subtotal=Decimal("100.00"),
            total=Decimal("100.00"),
        )

        response = self.admin_client.delete(
            f"/api/business-buyers/{buyer.pk}/"
        )

        self.assertEqual(response.status_code, 409, response.data)
        self.assertTrue(BusinessBuyer.objects.filter(pk=buyer.pk).exists())
        self.assertTrue(WholesaleOrder.objects.filter(pk=order.pk).exists())
