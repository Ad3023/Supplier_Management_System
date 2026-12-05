import hashlib
import hmac
import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from unittest.mock import patch

from .models import (
    BusinessBuyer,
    Category,
    Inventory,
    Product,
    WholesaleOrder,
    WholesalePayment,
)
from .roles import BUSINESS_BUYER_ROLE, SUPPLIER_ADMIN_ROLE, SUPPLIER_STAFF_ROLE
from .chapa_payments import ChapaPendingPayment

User = get_user_model()


class WholesaleOrderApiTests(APITestCase):
    def setUp(self):
        buyer_group, _ = Group.objects.get_or_create(name=BUSINESS_BUYER_ROLE)
        admin_group, _ = Group.objects.get_or_create(name=SUPPLIER_ADMIN_ROLE)
        staff_group, _ = Group.objects.get_or_create(name=SUPPLIER_STAFF_ROLE)
        self.buyer = BusinessBuyer.objects.create(
            company_name="Order Buyer PLC",
            contact_name="Buyer Contact",
            email="order-buyer@example.test",
            status=BusinessBuyer.Status.APPROVED,
        )
        self.buyer_user = User.objects.create_user(
            username="order-buyer",
            email=self.buyer.email,
            password="Secure-Order-Buyer-Passphrase-907!",
        )
        self.buyer_user.groups.add(buyer_group)
        self.buyer.user = self.buyer_user
        self.buyer.save(update_fields=["user", "updated_at"])
        self.buyer_client = APIClient()
        self.buyer_client.force_authenticate(user=self.buyer_user)

        self.admin = User.objects.create_user(
            username="order-admin",
            password="Secure-Order-Admin-Passphrase-907!",
        )
        self.admin.groups.add(admin_group)
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)

        self.staff = User.objects.create_user(
            username="order-staff",
            password="Secure-Order-Staff-Passphrase-907!",
        )
        self.staff.groups.add(staff_group)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=self.staff)

        self.category = Category.objects.create(name="Orderable supplies")
        self.product = Product.objects.create(
            name="Bulk paper",
            sku="ORDER-PAPER",
            category=self.category,
            wholesale_price="12.50",
            minimum_order_quantity=5,
            is_published=True,
        )
        self.inventory = Inventory.objects.create(
            product=self.product,
            physical_stock=100,
            reserved_stock=2,
        )

    def add_product_to_cart(self, quantity=5):
        response = self.buyer_client.post(
            "/api/buyer/cart/",
            {"product_id": self.product.pk, "quantity": quantity},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return response

    def place_order(self):
        self.add_product_to_cart()
        response = self.buyer_client.post("/api/buyer/orders/", {}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response

    def test_cart_read_removes_products_that_are_no_longer_published(self):
        self.add_product_to_cart()
        self.product.is_published = False
        self.product.save(update_fields=["is_published", "updated_at"])

        response = self.buyer_client.get("/api/buyer/cart/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"], [])
        self.assertEqual(self.buyer.cart.items.count(), 0)

    def test_order_snapshots_prices_reserves_stock_and_clears_the_cart(self):
        response = self.place_order()
        order_number = response.data["order_number"]

        self.assertEqual(response.data["status"], WholesaleOrder.Status.AWAITING_PAYMENT)
        self.assertEqual(response.data["payment_status"], WholesaleOrder.PaymentStatus.PENDING)
        self.assertEqual(response.data["currency"], "ETB")
        self.assertEqual(response.data["subtotal"], "62.50")
        self.assertEqual(response.data["total"], "62.50")
        self.assertEqual(response.data["items"][0]["unit_price"], "12.50")
        self.assertEqual(response.data["items"][0]["line_total"], "62.50")

        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 7)
        self.assertEqual(self.inventory.physical_stock, 100)
        self.assertEqual(self.buyer_client.get("/api/buyer/cart/").data["items"], [])

        self.product.name = "Updated paper name"
        self.product.wholesale_price = "15.00"
        self.product.save(update_fields=["name", "wholesale_price", "updated_at"])
        detail = self.buyer_client.get(f"/api/buyer/orders/{order_number}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["items"][0]["product_name"], "Bulk paper")
        self.assertEqual(detail.data["items"][0]["unit_price"], "12.50")

        other_buyer = BusinessBuyer.objects.create(
            company_name="Another Buyer PLC",
            contact_name="Another Contact",
            email="another-order-buyer@example.test",
            status=BusinessBuyer.Status.APPROVED,
        )
        other_user = User.objects.create_user(
            username="another-order-buyer",
            email=other_buyer.email,
            password="Secure-Another-Buyer-Passphrase-907!",
        )
        other_user.groups.add(
            Group.objects.get(name=BUSINESS_BUYER_ROLE),
        )
        other_buyer.user = other_user
        other_buyer.save(update_fields=["user", "updated_at"])
        other_client = APIClient()
        other_client.force_authenticate(user=other_user)
        self.assertEqual(
            other_client.get(f"/api/buyer/orders/{order_number}/").status_code,
            404,
        )

    def test_order_creation_rejects_client_supplied_totals_and_insufficient_stock(self):
        self.add_product_to_cart()
        tampered = self.buyer_client.post(
            "/api/buyer/orders/",
            {"total": "0.01", "payment_status": "paid"},
            format="json",
        )
        self.assertEqual(tampered.status_code, 400)
        self.assertEqual(WholesaleOrder.objects.count(), 0)

        self.product.minimum_order_quantity = 6
        self.product.save(update_fields=["minimum_order_quantity", "updated_at"])
        below_moq = self.buyer_client.post("/api/buyer/orders/", {}, format="json")
        self.assertEqual(below_moq.status_code, 400)
        self.assertEqual(WholesaleOrder.objects.count(), 0)

        self.product.minimum_order_quantity = 5
        self.product.save(update_fields=["minimum_order_quantity", "updated_at"])
        self.inventory.physical_stock = 6
        self.inventory.reserved_stock = 2
        self.inventory.save(update_fields=["physical_stock", "reserved_stock", "updated_at"])
        out_of_stock = self.buyer_client.post("/api/buyer/orders/", {}, format="json")
        self.assertEqual(out_of_stock.status_code, 400)
        self.assertEqual(WholesaleOrder.objects.count(), 0)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 2)

    def test_canceling_unpaid_order_releases_reservation_and_preserves_history(self):
        order_response = self.place_order()
        order_number = order_response.data["order_number"]
        product_id = self.product.pk

        deleted_while_ordered = self.admin_client.delete(f"/api/products/{product_id}/")
        self.assertEqual(deleted_while_ordered.status_code, 400)
        self.assertTrue(Product.objects.filter(pk=product_id).exists())

        cancelled = self.buyer_client.post(
            f"/api/buyer/orders/{order_number}/cancel/",
            {},
            format="json",
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.assertEqual(cancelled.data["status"], WholesaleOrder.Status.CANCELLED)
        self.assertEqual(
            cancelled.data["payment_status"],
            WholesaleOrder.PaymentStatus.CANCELLED,
        )
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 2)

        deleted_after_cancel = self.admin_client.delete(f"/api/products/{product_id}/")
        self.assertEqual(deleted_after_cancel.status_code, 204)
        detail = self.buyer_client.get(f"/api/buyer/orders/{order_number}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["items"][0]["product_name"], "Bulk paper")

    def initialize_chapa(self, order_number):
        with override_settings(
            CHAPA_CALLBACK_URL="https://api.example.test/api/payments/chapa/callback/",
            CHAPA_SECRET_KEY="test-secret",
        ), patch("core.chapa_payments.chapa_api_request") as chapa_request:
            chapa_request.return_value = {
                "status": "success",
                "data": {"checkout_url": "https://checkout.chapa.co/checkout/payment/test-session"},
            }
            response = self.buyer_client.post(
                f"/api/buyer/orders/{order_number}/payment/initialize/",
                {},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        return response

    def test_chapa_checkout_uses_order_totals_and_verification_confirms_payment(self):
        order_response = self.place_order()
        order_number = order_response.data["order_number"]

        with override_settings(
            CHAPA_CALLBACK_URL="https://api.example.test/api/payments/chapa/callback/",
            CHAPA_SECRET_KEY="test-secret",
        ), patch("core.chapa_payments.chapa_api_request") as chapa_request:
            chapa_request.return_value = {
                "status": "success",
                "data": {"checkout_url": "https://checkout.chapa.co/checkout/payment/test-session"},
            }
            initialized = self.buyer_client.post(
                f"/api/buyer/orders/{order_number}/payment/initialize/",
                {},
                format="json",
            )
            self.assertEqual(initialized.status_code, 200, initialized.data)
            payload = chapa_request.call_args.args[2]
            self.assertEqual(payload["amount"], "62.50")
            self.assertEqual(payload["currency"], "ETB")
            self.assertEqual(payload["email"], self.buyer.email)
            self.assertEqual(payload["callback_url"], "https://api.example.test/api/payments/chapa/callback/")
            self.assertEqual(payload["tx_ref"], WholesalePayment.objects.get().tx_ref)
            self.assertEqual(
                initialized.data["checkout_url"],
                "https://checkout.chapa.co/checkout/payment/test-session",
            )

        payment = WholesalePayment.objects.get()
        with override_settings(CHAPA_SECRET_KEY="test-secret"), patch(
            "core.chapa_payments.chapa_api_request"
        ) as chapa_request:
            chapa_request.return_value = {
                "status": "success",
                "data": {
                    "tx_ref": payment.tx_ref,
                    "status": "success",
                    "amount": "62.50",
                    "currency": "ETB",
                    "reference": "CHAPA-REFERENCE",
                },
            }
            verified = self.buyer_client.post(
                f"/api/buyer/orders/{order_number}/payment/verify/",
                {},
                format="json",
            )
            self.assertEqual(verified.status_code, 200, verified.data)

        self.assertEqual(verified.data["payment_status"], WholesaleOrder.PaymentStatus.PAID)
        self.assertEqual(verified.data["order_status"], WholesaleOrder.Status.CONFIRMED)
        payment.refresh_from_db()
        self.assertEqual(payment.status, WholesalePayment.Status.SUCCEEDED)
        self.assertEqual(payment.provider_reference, "CHAPA-REFERENCE")

    def test_unmatched_verified_amount_does_not_confirm_order(self):
        order_response = self.place_order()
        order_number = order_response.data["order_number"]
        self.initialize_chapa(order_number)
        payment = WholesalePayment.objects.get()

        with override_settings(CHAPA_SECRET_KEY="test-secret"), patch(
            "core.chapa_payments.chapa_api_request"
        ) as chapa_request:
            chapa_request.return_value = {
                "status": "success",
                "data": {
                    "tx_ref": payment.tx_ref,
                    "status": "success",
                    "amount": "1.00",
                    "currency": "ETB",
                    "reference": "CHAPA-REFERENCE",
                },
            }
            response = self.buyer_client.post(
                f"/api/buyer/orders/{order_number}/payment/verify/",
                {},
                format="json",
            )

        self.assertEqual(response.status_code, 503)
        order = WholesaleOrder.objects.get(order_number=order_number)
        self.assertEqual(order.payment_status, WholesaleOrder.PaymentStatus.PENDING)
        self.assertEqual(order.status, WholesaleOrder.Status.AWAITING_PAYMENT)
        payment.refresh_from_db()
        self.assertEqual(payment.status, WholesalePayment.Status.PENDING)

    def test_chapa_pending_response_keeps_order_unpaid(self):
        order_number = self.place_order().data["order_number"]
        self.initialize_chapa(order_number)

        with override_settings(CHAPA_SECRET_KEY="test-secret"), patch(
            "core.chapa_payments.chapa_api_request",
            side_effect=ChapaPendingPayment,
        ):
            response = self.buyer_client.post(
                f"/api/buyer/orders/{order_number}/payment/verify/",
                {},
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["transaction_status"], WholesalePayment.Status.PENDING)
        self.assertEqual(response.data["payment_status"], WholesaleOrder.PaymentStatus.PENDING)

    def test_chapa_webhook_requires_signature_and_verifies_with_provider(self):
        order_number = self.place_order().data["order_number"]
        self.initialize_chapa(order_number)
        payment = WholesalePayment.objects.get()
        payload = {"event": "charge.success", "tx_ref": payment.tx_ref, "status": "success"}
        raw_body = json.dumps(payload).encode("utf-8")
        signature = hmac.new(
            b"webhook-secret",
            raw_body,
            hashlib.sha256,
        ).hexdigest()

        with override_settings(CHAPA_WEBHOOK_SECRET="webhook-secret"), patch(
            "core.chapa_payments.chapa_api_request"
        ) as chapa_request:
            invalid = self.buyer_client.generic(
                "POST",
                "/api/payments/chapa/webhook/",
                raw_body,
                content_type="application/json",
            )
            self.assertEqual(invalid.status_code, 403)
            chapa_request.assert_not_called()

            chapa_request.return_value = {
                "status": "success",
                "data": {
                    "tx_ref": payment.tx_ref,
                    "status": "success",
                    "amount": "62.50",
                    "currency": "ETB",
                    "reference": "CHAPA-REFERENCE",
                },
            }
            valid = self.buyer_client.generic(
                "POST",
                "/api/payments/chapa/webhook/",
                raw_body,
                content_type="application/json",
                HTTP_X_CHAPA_SIGNATURE=signature,
            )

        self.assertEqual(valid.status_code, 200, valid.data)
        self.assertEqual(
            WholesaleOrder.objects.get(order_number=order_number).payment_status,
            WholesaleOrder.PaymentStatus.PAID,
        )

    def test_cancelling_order_closes_active_chapa_session_first(self):
        order_number = self.place_order().data["order_number"]
        self.initialize_chapa(order_number)
        payment = WholesalePayment.objects.get()

        with override_settings(CHAPA_SECRET_KEY="test-secret"), patch(
            "core.chapa_payments.chapa_api_request",
            return_value={"status": "success"},
        ) as chapa_request:
            response = self.buyer_client.post(
                f"/api/buyer/orders/{order_number}/cancel/",
                {},
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        chapa_request.assert_called_once_with("PUT", f"cancel/{payment.tx_ref}")
        payment.refresh_from_db()
        self.assertEqual(payment.status, WholesalePayment.Status.CANCELLED)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 2)

    def test_order_cancellation_keeps_reservation_when_chapa_payment_is_still_pending(self):
        order_number = self.place_order().data["order_number"]
        self.initialize_chapa(order_number)

        with override_settings(CHAPA_SECRET_KEY="test-secret"), patch(
            "core.chapa_payments.chapa_api_request",
            side_effect=[{"status": "failed"}, ChapaPendingPayment],
        ):
            response = self.buyer_client.post(
                f"/api/buyer/orders/{order_number}/cancel/",
                {},
                format="json",
            )

        self.assertEqual(response.status_code, 503)
        order = WholesaleOrder.objects.get(order_number=order_number)
        self.assertEqual(order.status, WholesaleOrder.Status.AWAITING_PAYMENT)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved_stock, 7)

    def test_supplier_cannot_fake_payment_and_staff_can_track_only_paid_orders(self):
        order_response = self.place_order()
        order_number = order_response.data["order_number"]

        fake_payment = self.staff_client.patch(
            f"/api/orders/{order_number}/",
            {"payment_status": "paid"},
            format="json",
        )
        self.assertEqual(fake_payment.status_code, 400)
        pending_fulfillment = self.staff_client.patch(
            f"/api/orders/{order_number}/",
            {"status": "processing"},
            format="json",
        )
        self.assertEqual(pending_fulfillment.status_code, 400)

        order = WholesaleOrder.objects.get(order_number=order_number)
        order.payment_status = WholesaleOrder.PaymentStatus.PAID
        order.status = WholesaleOrder.Status.CONFIRMED
        order.save(update_fields=["payment_status", "status", "updated_at"])

        processing = self.staff_client.patch(
            f"/api/orders/{order_number}/",
            {"status": "processing"},
            format="json",
        )
        self.assertEqual(processing.status_code, 200, processing.data)
        missing_tracking = self.staff_client.patch(
            f"/api/orders/{order_number}/",
            {"status": "shipped"},
            format="json",
        )
        self.assertEqual(missing_tracking.status_code, 400)
        shipped = self.staff_client.patch(
            f"/api/orders/{order_number}/",
            {
                "status": "shipped",
                "tracking_carrier": "Freight Co",
                "tracking_number": "TRACK-12345",
            },
            format="json",
        )
        self.assertEqual(shipped.status_code, 200, shipped.data)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.physical_stock, 95)
        self.assertEqual(self.inventory.reserved_stock, 2)

        updated_tracking = self.staff_client.patch(
            f"/api/orders/{order_number}/",
            {"status": "shipped", "tracking_number": "TRACK-UPDATED"},
            format="json",
        )
        self.assertEqual(updated_tracking.status_code, 200, updated_tracking.data)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.physical_stock, 95)
        self.assertEqual(self.inventory.reserved_stock, 2)

        delivered = self.staff_client.patch(
            f"/api/orders/{order_number}/",
            {"status": "delivered"},
            format="json",
        )
        self.assertEqual(delivered.status_code, 200, delivered.data)

        buyer_detail = self.buyer_client.get(f"/api/buyer/orders/{order_number}/")
        self.assertEqual(buyer_detail.data["tracking_number"], "TRACK-UPDATED")
        self.assertEqual(buyer_detail.data["status"], WholesaleOrder.Status.DELIVERED)

    def test_orders_are_isolated_by_role_and_buyer(self):
        self.assertIn(self.buyer_client.get("/api/orders/").status_code, (401, 403))
        self.assertIn(self.admin_client.get("/api/buyer/orders/").status_code, (401, 403))
        self.assertIn(self.admin_client.get("/api/orders/").status_code, (200,))

        not_logged_in = APIClient()
        self.assertIn(not_logged_in.get("/api/orders/").status_code, (401, 403))

