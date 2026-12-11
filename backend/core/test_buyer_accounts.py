
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from .models import (
    BusinessBuyer,
    BuyerCart,
    BuyerCartItem,
    Category,
    Inventory,
    Product,
)
from .roles import BUSINESS_BUYER_ROLE, SUPPLIER_ADMIN_ROLE

User = get_user_model()


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class BuyerAccountApiTests(APITestCase):
    def setUp(self):
        admin_group, _ = Group.objects.get_or_create(name=SUPPLIER_ADMIN_ROLE)
        self.admin = User.objects.create_user(
            username="buyer-account-admin",
            password="Secure-Admin-Buyer-Account-49!",
        )
        self.admin.groups.add(admin_group)
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)

    def create_buyer(self, company_name, status=BusinessBuyer.Status.PENDING):
        return BusinessBuyer.objects.create(
            company_name=company_name,
            contact_name="Procurement Contact",
            email=f"{company_name.lower().replace(' ', '.')}@example.test",
            status=status,
        )

    def activate_buyer(self, buyer):
        approved = self.admin_client.post(
            f"/api/business-buyers/{buyer.pk}/review/",
            {"status": BusinessBuyer.Status.APPROVED},
            format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)

        activation_url = approved.data.get("activation_url")
        self.assertTrue(activation_url)

        query = parse_qs(urlsplit(activation_url).query)

        activation = self.client.post(
            "/api/buyer-auth/activate/",
            {
                "buyer_id": buyer.pk,
                "token": query["token"][0],
                "password": "Buyer-Secure-Passphrase-907!",
            },
            format="json",
        )
        self.assertEqual(activation.status_code, 201, activation.data)

        return query["token"][0]

    def buyer_client(self, buyer, password="Buyer-Secure-Passphrase-907!"):
        client = APIClient()
        response = client.post(
            "/api/buyer-auth/login/",
            {"email": buyer.email, "password": password},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return client

    def test_supplier_approval_one_time_activation_and_buyer_login(self):
        buyer = self.create_buyer("Approved Buyer")
        token = self.activate_buyer(buyer)
        buyer.refresh_from_db()

        self.assertEqual(buyer.status, BusinessBuyer.Status.APPROVED)
        self.assertIsNotNone(buyer.user_id)
        self.assertEqual(buyer.activation_token_hash, "")

        client = self.buyer_client(buyer)
        current = client.get("/api/buyer-auth/me/")
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.data["buyer"]["id"], buyer.pk)
        self.assertIn(client.get("/api/products/").status_code, (401, 403))
        self.assertIn(client.get("/api/business-buyers/").status_code, (401, 403))

        reused = self.client.post(
            "/api/buyer-auth/activate/",
            {
                "buyer_id": buyer.pk,
                "token": token,
                "password": "Another-Secure-Passphrase-908!",
            },
            format="json",
        )
        self.assertEqual(reused.status_code, 400)

    def test_buyer_approval_returns_activation_link_without_email(self):
        buyer = self.create_buyer("Activation Link Buyer")

        response = self.admin_client.post(
            f"/api/business-buyers/{buyer.pk}/review/",
            {"status": BusinessBuyer.Status.APPROVED},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data.get("activation_url"))

        buyer.refresh_from_db()

        self.assertEqual(buyer.status, BusinessBuyer.Status.APPROVED)
        self.assertTrue(buyer.api_key_hash)
        self.assertTrue(buyer.activation_token_hash)
        self.assertIsNone(buyer.user_id)

    def test_existing_supplier_email_must_be_resolved_before_buyer_approval(self):
        buyer = self.create_buyer("Email Conflict Buyer")
        User.objects.create_user(
            username="existing-email-owner",
            email=buyer.email,
            password="Secure-Other-Account-Passphrase-907!",
        )

        rejected = self.admin_client.post(
            f"/api/business-buyers/{buyer.pk}/review/",
            {"status": BusinessBuyer.Status.APPROVED},
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)
        buyer.refresh_from_db()
        self.assertEqual(buyer.status, BusinessBuyer.Status.PENDING)

        updated = self.admin_client.patch(
            f"/api/business-buyers/{buyer.pk}/",
            {"email": "updated-buyer@example.test"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.data)

        approved = self.admin_client.post(
            f"/api/business-buyers/{buyer.pk}/review/",
            {"status": BusinessBuyer.Status.APPROVED},
            format="json",
        )
        self.assertEqual(approved.status_code, 200, approved.data)

    def test_cart_enforces_moq_and_uses_server_price_without_exposing_stock(self):
        buyer = self.create_buyer("Cart Buyer", status=BusinessBuyer.Status.APPROVED)
        buyer_group, _ = Group.objects.get_or_create(name=BUSINESS_BUYER_ROLE)
        user = User.objects.create_user(
            username="cart-buyer",
            email=buyer.email,
            password="Buyer-Secure-Passphrase-907!",
        )
        user.groups.add(buyer_group)
        buyer.user = user
        buyer.save(update_fields=["user", "updated_at"])

        category = Category.objects.create(name="Cart supplies")
        product = Product.objects.create(
            name="Wholesale paper",
            sku="CART-PAPER",
            category=category,
            wholesale_price="12.50",
            minimum_order_quantity=5,
            is_published=True,
        )
        inventory = Inventory.objects.create(product=product, physical_stock=100)
        client = self.buyer_client(buyer)

        below_moq = client.post(
            "/api/buyer/cart/",
            {"product_id": product.pk, "quantity": 4},
            format="json",
        )
        self.assertEqual(below_moq.status_code, 400)
        self.assertFalse(hasattr(buyer, "cart"))

        added = client.post(
            "/api/buyer/cart/",
            {
                "product_id": product.pk,
                "quantity": 5,
                "wholesale_price": "0.01",
                "physical_stock": 0,
            },
            format="json",
        )
        self.assertEqual(added.status_code, 200, added.data)
        self.assertEqual(added.data["subtotal"], "62.50")
        item = added.data["items"][0]
        self.assertEqual(item["line_total"], "62.50")
        self.assertNotIn("physical_stock", item["product"])
        self.assertNotIn("available_stock", item["product"])

        product.refresh_from_db()
        inventory.refresh_from_db()
        self.assertEqual(str(product.wholesale_price), "12.50")
        self.assertEqual(inventory.physical_stock, 100)

        second_add = client.post(
            "/api/buyer/cart/",
            {"product_id": product.pk, "quantity": 5},
            format="json",
        )
        self.assertEqual(second_add.data["items"][0]["quantity"], 10)
        item_id = second_add.data["items"][0]["id"]

        below_moq_update = client.patch(
            f"/api/buyer/cart/items/{item_id}/",
            {"quantity": 4},
            format="json",
        )
        self.assertEqual(below_moq_update.status_code, 400)

        updated = client.patch(
            f"/api/buyer/cart/items/{item_id}/",
            {"quantity": 8},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["subtotal"], "100.00")

        removed = client.delete(f"/api/buyer/cart/items/{item_id}/")
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(removed.data["items"], [])
        self.assertEqual(removed.data["subtotal"], "0.00")

        other_buyer = self.create_buyer(
            "Other Cart Buyer",
            status=BusinessBuyer.Status.APPROVED,
        )
        other_user = User.objects.create_user(
            username="other-cart-buyer",
            email=other_buyer.email,
            password="Another-Secure-Passphrase-907!",
        )
        other_user.groups.add(buyer_group)
        other_buyer.user = other_user
        other_buyer.save(update_fields=["user", "updated_at"])

        other_cart = BuyerCart.objects.create(buyer=other_buyer)
        other_item = BuyerCartItem.objects.create(
            cart=other_cart,
            product=product,
            quantity=5,
        )
        private_item = client.patch(
            f"/api/buyer/cart/items/{other_item.pk}/",
            {"quantity": 8},
            format="json",
        )
        self.assertEqual(private_item.status_code, 400)
        self.assertEqual(other_item.quantity, 5)

        supplier_cart = self.admin_client.get("/api/buyer/cart/")
        self.assertIn(supplier_cart.status_code, (401, 403))

    def test_approved_buyer_can_generate_api_key(self):
        buyer = self.create_buyer("API Key Buyer")
        self.activate_buyer(buyer)
        client = self.buyer_client(buyer)

        response = client.post("/api/buyer-auth/api-key/", {}, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["api_key"].startswith("b2b_"))

        buyer.refresh_from_db()
        self.assertTrue(buyer.api_key_hash)
        self.assertTrue(buyer.api_key_prefix)

        integration = APIClient()
        integration.credentials(
            HTTP_X_BUYER_API_KEY=response.data["api_key"]
        )
        identity = integration.get("/api/buyer-integration/me/", secure=True)

        self.assertEqual(identity.status_code, 200, identity.data)

    def test_regenerating_api_key_invalidates_previous_key(self):
        buyer = self.create_buyer("API Key Rotation Buyer")
        self.activate_buyer(buyer)
        client = self.buyer_client(buyer)

        first = client.post("/api/buyer-auth/api-key/", {}, format="json")
        self.assertEqual(first.status_code, 200, first.data)

        second = client.post("/api/buyer-auth/api-key/", {}, format="json")
        self.assertEqual(second.status_code, 200, second.data)
        self.assertNotEqual(first.data["api_key"], second.data["api_key"])

        old_client = APIClient()
        old_client.credentials(
            HTTP_X_BUYER_API_KEY=first.data["api_key"]
        )
        old_response = old_client.get("/api/buyer-integration/me/", secure=True)
        self.assertIn(old_response.status_code, (401, 403))

        new_client = APIClient()
        new_client.credentials(
            HTTP_X_BUYER_API_KEY=second.data["api_key"]
        )
        new_response = new_client.get("/api/buyer-integration/me/", secure=True)
        self.assertEqual(new_response.status_code, 200, new_response.data)

    def test_unauthenticated_and_pending_buyers_cannot_generate_api_keys(self):
        anonymous = self.client.post(
            "/api/buyer-auth/api-key/", {}, format="json"
        )
        self.assertIn(anonymous.status_code, (401, 403))

        pending = self.create_buyer("Pending API Key Buyer")
        pending_client = APIClient()
        pending_response = pending_client.post(
            "/api/buyer-auth/api-key/", {}, format="json"
        )
        self.assertIn(pending_response.status_code, (401, 403))


