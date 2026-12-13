import uuid

from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from .buyer_credentials import issue_buyer_api_key
from .models import (
    BusinessBuyer,
    Category,
    Inventory,
    Product,
    WholesaleOrder,
)


@override_settings(DEBUG=True)
class BuyerAPIKeyIntegrationTests(APITestCase):
    def setUp(self):
        self.buyer = BusinessBuyer.objects.create(
            company_name="Integration Buyer PLC",
            contact_name="Integration Contact",
            email="integration-buyer@example.test",
            status=BusinessBuyer.Status.APPROVED,
        )
        self.api_key = issue_buyer_api_key(self.buyer)
        self.buyer.save(update_fields=[
            "api_key_prefix",
            "api_key_hash",
            "api_key_last_rotated_at",
            "updated_at",
        ])

        self.client = APIClient()
        self.client.credentials(HTTP_X_BUYER_API_KEY=self.api_key)

        self.category = Category.objects.create(name="Integration Supplies")
        self.product = Product.objects.create(
            name="Bulk Integration Paper",
            sku="INTEGRATION-PAPER",
            category=self.category,
            wholesale_price="12.50",
            minimum_order_quantity=5,
            is_published=True,
        )
        self.inventory = Inventory.objects.create(
            product=self.product,
            physical_stock=100,
            reserved_stock=0,
        )

    def test_api_key_can_access_identity_and_catalog(self):
        identity = self.client.get("/api/buyer-api/v1/me/")
        self.assertEqual(identity.status_code, 200)
        self.assertEqual(identity.data["buyer_id"], self.buyer.pk)

        categories = self.client.get("/api/buyer-api/v1/categories/")
        self.assertEqual(categories.status_code, 200)

        products = self.client.get("/api/buyer-api/v1/products/")
        self.assertEqual(products.status_code, 200)
        self.assertEqual(len(products.data["results"]), 1)
        self.assertEqual(products.data["results"][0]["sku"], "INTEGRATION-PAPER")
        self.assertEqual(products.data["results"][0]["available_stock"], 100)

    def test_api_key_can_add_to_cart_and_create_order(self):
        add_response = self.client.post(
            "/api/buyer-api/v1/cart/",
            {"product_id": self.product.pk, "quantity": 5},
            format="json",
        )
        self.assertEqual(add_response.status_code, 200, add_response.data)
        self.assertEqual(len(add_response.data["items"]), 1)

        order_response = self.client.post(
            "/api/buyer-api/v1/orders/",
            {},
            format="json",
        )
        self.assertEqual(order_response.status_code, 201, order_response.data)
        self.assertEqual(order_response.data["subtotal"], "62.50")
        self.assertEqual(order_response.data["items"][0]["sku"], "INTEGRATION-PAPER")

        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 5)

        order_number = order_response.data["order_number"]
        detail = self.client.get(
            f"/api/buyer-api/v1/orders/{order_number}/"
        )
        self.assertEqual(detail.status_code, 200)

        listing = self.client.get("/api/buyer-api/v1/orders/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)

    def test_buyer_cannot_access_another_buyers_order(self):
        add_response = self.client.post(
            "/api/buyer-api/v1/cart/",
            {"product_id": self.product.pk, "quantity": 5},
            format="json",
        )
        self.assertEqual(add_response.status_code, 200)

        order_response = self.client.post(
            "/api/buyer-api/v1/orders/",
            {},
            format="json",
        )
        self.assertEqual(order_response.status_code, 201)

        other_buyer = BusinessBuyer.objects.create(
            company_name="Other Integration Buyer PLC",
            contact_name="Other Contact",
            email="other-integration@example.test",
            status=BusinessBuyer.Status.APPROVED,
        )
        other_key = issue_buyer_api_key(other_buyer)
        other_buyer.save(update_fields=[
            "api_key_prefix",
            "api_key_hash",
            "api_key_last_rotated_at",
            "updated_at",
        ])

        other_client = APIClient()
        other_client.credentials(HTTP_X_BUYER_API_KEY=other_key)

        order_number = order_response.data["order_number"]
        response = other_client.get(
            f"/api/buyer-api/v1/orders/{order_number}/"
        )
        self.assertEqual(response.status_code, 404)

    def test_api_key_is_required(self):
        anonymous_client = APIClient()
        response = anonymous_client.get("/api/buyer-api/v1/products/")
        self.assertEqual(response.status_code, 401)

    def test_suspended_buyer_key_is_rejected(self):
        self.buyer.status = BusinessBuyer.Status.SUSPENDED
        self.buyer.save(update_fields=["status", "updated_at"])

        response = self.client.get("/api/buyer-api/v1/me/")
        self.assertEqual(response.status_code, 401)

    def test_direct_api_order_and_idempotent_retry(self):
        reference = str(uuid.uuid4())
        payload = {
            "buyer_reference": reference,
            "items": [
                {
                    "product_id": self.product.pk,
                    "buyer_product_id": "MY-LOCAL-PAPER-01",
                    "quantity": 5,
                }
            ],
        }

        first = self.client.post(
            "/api/buyer-api/v1/orders/",
            payload,
            format="json",
        )
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(first.data["subtotal"], "62.50")
        self.assertEqual(first.data["items"][0]["sku"], "INTEGRATION-PAPER")

        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 5)

        retry = self.client.post(
            "/api/buyer-api/v1/orders/",
            payload,
            format="json",
        )
        self.assertEqual(retry.status_code, 200, retry.data)
        self.assertEqual(retry.data["order_number"], first.data["order_number"])
        self.assertEqual(WholesaleOrder.objects.count(), 1)

        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 5)

    def test_direct_api_order_rejects_reused_reference_with_different_items(self):
        reference = str(uuid.uuid4())
        payload = {
            "buyer_reference": reference,
            "items": [
                {"product_id": self.product.pk, "quantity": 5}
            ],
        }

        first = self.client.post(
            "/api/buyer-api/v1/orders/",
            payload,
            format="json",
        )
        self.assertEqual(first.status_code, 201, first.data)

        changed_payload = {
            "buyer_reference": reference,
            "items": [
                {"product_id": self.product.pk, "quantity": 10}
            ],
        }
        second = self.client.post(
            "/api/buyer-api/v1/orders/",
            changed_payload,
            format="json",
        )
        self.assertEqual(second.status_code, 400, second.data)
        self.assertEqual(WholesaleOrder.objects.count(), 1)

        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 5)

    def test_client_cannot_supply_order_totals(self):
        response = self.client.post(
            "/api/buyer-api/v1/orders/",
            {"total": "0.01", "payment_status": "paid"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(WholesaleOrder.objects.count(), 0)
