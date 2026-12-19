
import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .catalog_views import CatalogPagination
from .buyer_api_views import BuyerAPIBaseView
from .models import (
    BuyerWebhookEvent,
    WholesaleOrder,
    WholesaleOrderDeliveryToken,
    WholesaleOrderItem,
)
from .order_serializers import (
    BuyerWholesaleOrderCreateSerializer,
    BuyerWholesaleOrderSerializer,
    SupplierWholesaleOrderSerializer,
    SupplierWholesaleOrderUpdateSerializer,
)
from .order_services import (
    place_order_from_cart,
    ship_order_inventory,
    record_order_status_change,
    queue_buyer_order_event,
)
from .chapa_payments import cancel_order_with_chapa
from .permissions import IsBusinessBuyer, IsSupplierMember


# ============================================================
# QR TOKEN HELPERS
# ============================================================

def hash_delivery_token(token):
    """Return the SHA-256 hash used to look up a delivery token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_delivery_token_cipher():
    """Return the Fernet cipher used to encrypt and recover QR tokens."""
    key = settings.QR_TOKEN_ENCRYPTION_KEY

    if not key:
        raise ImproperlyConfigured(
            "QR_TOKEN_ENCRYPTION_KEY must be configured before "
            "generating or restoring delivery QR labels."
        )

    try:
        return Fernet(key.encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured(
            "QR_TOKEN_ENCRYPTION_KEY is invalid. "
            "Configure a valid Fernet key."
        ) from exc


def encrypt_delivery_token(token):
    """Encrypt a QR token for future restoration and reprinting."""
    return get_delivery_token_cipher().encrypt(
        token.encode("utf-8")
    ).decode("utf-8")


def decrypt_delivery_token(encrypted_token):
    """Recover the original QR token from its encrypted database value."""
    try:
        return get_delivery_token_cipher().decrypt(
            encrypted_token.encode("utf-8")
        ).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError):
        return None


def get_delivery_labels(item, create_missing=False):
    """
    Restore existing active QR labels or create missing labels.

    Processing orders use ordered quantity.
    Shipped orders use shipped quantity.

    Existing active tokens are reused.
    Confirmed units are never reissued.
    Legacy tokens without encrypted values are preserved, not replaced.
    """

    if item.order.status == WholesaleOrder.Status.PROCESSING:
        target_quantity = item.quantity

    elif item.order.status == WholesaleOrder.Status.SHIPPED:
        target_quantity = item.shipped_quantity

    else:
        return [], 0

    delivery_tokens = list(
        WholesaleOrderDeliveryToken.objects.filter(
            item=item,
        ).order_by("unit_number", "id")
    )

    confirmed_unit_numbers = {
        token.unit_number
        for token in delivery_tokens
        if token.used_at is not None
    }

    active_tokens_by_unit = {}

    for delivery_token in delivery_tokens:
        if (
            delivery_token.used_at is None
            and delivery_token.revoked_at is None
        ):
            active_tokens_by_unit.setdefault(
                delivery_token.unit_number,
                delivery_token,
            )

    labels = []
    unrecoverable_legacy_labels = 0

    for unit_number in range(1, target_quantity + 1):

        if unit_number in confirmed_unit_numbers:
            continue

        existing_token = active_tokens_by_unit.get(unit_number)

        if existing_token is not None:

            if not existing_token.encrypted_token:
                unrecoverable_legacy_labels += 1
                continue

            token = decrypt_delivery_token(
                existing_token.encrypted_token
            )

            if token is None:
                unrecoverable_legacy_labels += 1
                continue

        elif create_missing:

            token = secrets.token_urlsafe(32)

            WholesaleOrderDeliveryToken.objects.create(
                item=item,
                unit_number=unit_number,
                token_hash=hash_delivery_token(token),
                encrypted_token=encrypt_delivery_token(token),
            )

        else:
            continue

        labels.append({
            "unit_number": unit_number,
            "product_name": item.product_name,
            "sku": item.sku,
            "color": item.color_name,
            "token": token,
        })

    return labels, unrecoverable_legacy_labels


# ============================================================
# SUPPLIER ORDER LIST
# ============================================================

class SupplierOrderListView(generics.ListAPIView):
    serializer_class = SupplierWholesaleOrderSerializer
    permission_classes = [IsSupplierMember]
    pagination_class = CatalogPagination

    filter_backends = [SearchFilter, OrderingFilter]

    search_fields = [
        "buyer_company_name",
        "buyer__email",
        "tracking_number",
    ]

    ordering_fields = [
        "created_at",
        "total",
        "status",
        "payment_status",
    ]

    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = (
            WholesaleOrder.objects
            .select_related("buyer")
            .prefetch_related("items")
        )

        order_status = self.request.query_params.get("status")

        if order_status:
            if order_status not in WholesaleOrder.Status.values:
                raise ValidationError({
                    "status": "Choose a valid order status."
                })

            queryset = queryset.filter(status=order_status)

        payment_status = self.request.query_params.get("payment_status")

        if payment_status:
            if payment_status not in WholesaleOrder.PaymentStatus.values:
                raise ValidationError({
                    "payment_status": "Choose a valid payment status."
                })

            queryset = queryset.filter(payment_status=payment_status)

        return queryset


# ============================================================
# SUPPLIER ORDER DETAIL AND FULFILLMENT
# ============================================================

class SupplierOrderDetailView(APIView):
    permission_classes = [IsSupplierMember]

    def get_order(self, order_number, *, lock=False):
        queryset = (
            WholesaleOrder.objects
            .select_related("buyer")
            .prefetch_related("items")
        )

        if lock:
            queryset = queryset.select_for_update()

        return get_object_or_404(
            queryset,
            order_number=order_number,
        )

    def get(self, request, order_number):
        order = self.get_order(order_number)

        return Response(
            SupplierWholesaleOrderSerializer(order).data
        )

    @method_decorator(csrf_protect)
    @transaction.atomic
    def patch(self, request, order_number):
        order = self.get_order(
            order_number,
            lock=True,
        )

        serializer = SupplierWholesaleOrderUpdateSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        updates = serializer.validated_data
        next_status = updates.get("status")

        # Suppliers must not manually mark orders as shipped
        # or delivered. These actions use the QR workflow.
        if next_status in {
            WholesaleOrder.Status.SHIPPED,
            WholesaleOrder.Status.DELIVERED,
        }:
            raise ValidationError({
                "status": (
                    "Shipment and delivery must use the QR "
                    "confirmation workflow."
                )
            })

        # Preserve existing cancellation workflow.
        if next_status == WholesaleOrder.Status.CANCELLED:

            if set(updates) != {"status"}:
                raise ValidationError({
                    "detail": (
                        "Cancel an order separately from tracking updates."
                    )
                })

            order = cancel_order_with_chapa(
                order.order_number
            )

            return Response(
                SupplierWholesaleOrderSerializer(order).data
            )

        if order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            raise ValidationError({
                "status": (
                    "Fulfillment is only available after "
                    "backend-verified payment."
                )
            })

        # Only allow Confirmed -> Processing.
        if next_status and next_status != order.status:

            if (
                order.status != WholesaleOrder.Status.CONFIRMED
                or next_status != WholesaleOrder.Status.PROCESSING
            ):
                raise ValidationError({
                    "status": "That order status transition is not allowed."
                })

            record_order_status_change(
                order,
                WholesaleOrder.Status.PROCESSING,
                changed_by=request.user,
            )

            order.status = WholesaleOrder.Status.PROCESSING

        elif not next_status:

            if order.status not in {
                WholesaleOrder.Status.PROCESSING,
                WholesaleOrder.Status.SHIPPED,
            }:
                raise ValidationError({
                    "tracking_number": (
                        "Tracking can only be updated during fulfillment."
                    )
                })

        # Keep existing tracking fields for backward compatibility.
        for field, value in updates.items():
            if field != "status":
                setattr(order, field, value)

        order.save()

        return Response(
            SupplierWholesaleOrderSerializer(order).data
        )


# ============================================================
# SUPPLIER SHIPMENT WITH QR CODES
# EXISTING SHIPMENT WORKFLOW - PRESERVED
# ============================================================

@method_decorator(csrf_protect, name="dispatch")
class SupplierOrderShipWithQRView(APIView):
    permission_classes = [IsSupplierMember]

    @transaction.atomic
    def post(self, request, order_number):

        order = get_object_or_404(
            WholesaleOrder.objects
            .select_for_update()
            .select_related("buyer"),
            order_number=order_number,
        )

        if order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            raise ValidationError({
                "payment": "The order must be paid before shipment."
            })

        if order.status not in {
            WholesaleOrder.Status.PROCESSING,
            WholesaleOrder.Status.SHIPPED,
        }:
            raise ValidationError({
                "status": (
                    "Only processing or shipped orders can "
                    "generate delivery QR codes."
                )
            })

        if order.status == WholesaleOrder.Status.PROCESSING:

            # Existing shipment workflow:
            # Deduct inventory exactly once when the supplier ships.
            ship_order_inventory(order)

            items = list(
                WholesaleOrderItem.objects
                .select_for_update()
                .filter(order=order)
                .order_by("pk")
            )

            if not items:
                raise ValidationError({
                    "items": "This order has no items."
                })

            for item in items:
                item.shipped_quantity = item.quantity
                item.save(update_fields=["shipped_quantity"])

            record_order_status_change(
                order,
                WholesaleOrder.Status.SHIPPED,
                changed_by=request.user,
            )

            order.status = WholesaleOrder.Status.SHIPPED

            order.save(
                update_fields=["status", "updated_at"]
            )

            queue_buyer_order_event(
                order,
                BuyerWebhookEvent.EventType.SHIPPED,
            )

        else:

            # Reprinting does not deduct inventory or repeat shipment events.
            items = list(
                WholesaleOrderItem.objects
                .select_for_update()
                .filter(order=order)
                .order_by("pk")
            )

            if not items:
                raise ValidationError({
                    "items": "This order has no items."
                })

        labels = []
        unrecoverable_legacy_labels = 0

        for item in items:

            item_labels, legacy_count = get_delivery_labels(
                item,
                create_missing=True,
            )

            labels.extend(item_labels)
            unrecoverable_legacy_labels += legacy_count

        response_data = {
            "detail": "Shipment QR labels generated successfully.",
            "order_number": str(order.order_number),
            "status": order.status,
            "labels": labels,
            "unrecoverable_legacy_labels": unrecoverable_legacy_labels,
        }

        if unrecoverable_legacy_labels:
            response_data["warning"] = (
                "Some older QR labels cannot be restored because "
                "their original tokens were not encrypted. "
                "Those existing QR codes have not been revoked."
            )

        return Response(response_data)


# ============================================================
# SUPPLIER GENERATES QR WITHOUT SHIPPING
# NEW PROCESSING ORDER WORKFLOW
# ============================================================

@method_decorator(csrf_protect, name="dispatch")
class SupplierOrderGenerateDeliveryQRView(APIView):
    """
    Generate or restore QR labels without shipping the order.

    This endpoint does not:
    - Deduct physical inventory.
    - Change the order status.
    - Change shipped_quantity.
    - Create a SHIPPED status history entry.
    - Send a SHIPPED webhook.
    """

    permission_classes = [IsSupplierMember]

    @transaction.atomic
    def post(self, request, order_number):

        order = get_object_or_404(
            WholesaleOrder.objects
            .select_for_update()
            .select_related("buyer"),
            order_number=order_number,
        )

        if order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            raise ValidationError({
                "payment": "The order must be paid before generating QR labels."
            })

        if order.status != WholesaleOrder.Status.PROCESSING:
            raise ValidationError({
                "status": (
                    "QR labels can only be generated "
                    "for processing orders."
                )
            })

        items = list(
            WholesaleOrderItem.objects
            .select_for_update()
            .filter(order=order)
            .order_by("pk")
        )

        if not items:
            raise ValidationError({
                "items": "This order has no items."
            })

        labels = []
        unrecoverable_legacy_labels = 0

        for item in items:

            item_labels, legacy_count = get_delivery_labels(
                item,
                create_missing=True,
            )

            labels.extend(item_labels)
            unrecoverable_legacy_labels += legacy_count

        response_data = {
            "detail": "Delivery QR labels generated successfully.",
            "order_number": str(order.order_number),
            "status": order.status,
            "labels": labels,
            "unrecoverable_legacy_labels": unrecoverable_legacy_labels,
        }

        if unrecoverable_legacy_labels:
            response_data["warning"] = (
                "Some older QR labels cannot be restored because "
                "their original tokens were not encrypted. "
                "Those existing QR codes have not been revoked."
            )

        return Response(response_data)


# ============================================================
# SUPPLIER RESTORES EXISTING QR LABELS
# ============================================================

class SupplierOrderDeliveryQRView(APIView):
    """
    Restore existing QR labels without generating new tokens.

    Supports paid Processing and Shipped orders.
    """

    permission_classes = [IsSupplierMember]

    def get(self, request, order_number):

        order = get_object_or_404(
            WholesaleOrder.objects.select_related("buyer"),
            order_number=order_number,
            status__in=[
                WholesaleOrder.Status.PROCESSING,
                WholesaleOrder.Status.SHIPPED,
            ],
            payment_status=WholesaleOrder.PaymentStatus.PAID,
        )

        items = list(
            WholesaleOrderItem.objects
            .filter(order=order)
            .order_by("pk")
        )

        labels = []
        unrecoverable_legacy_labels = 0

        for item in items:

            item_labels, legacy_count = get_delivery_labels(
                item,
                create_missing=False,
            )

            labels.extend(item_labels)
            unrecoverable_legacy_labels += legacy_count

        response_data = {
            "order_number": str(order.order_number),
            "status": order.status,
            "labels": labels,
            "unrecoverable_legacy_labels": unrecoverable_legacy_labels,
        }

        if unrecoverable_legacy_labels:
            response_data["warning"] = (
                "Some older QR labels cannot be restored because "
                "their original tokens were not encrypted. "
                "Those existing QR codes have not been revoked."
            )

        return Response(response_data)


# ============================================================
# BUYER QR PREVIEW
# ============================================================

# ============================================================
# BUYER QR PREVIEW
# ============================================================

class BuyerDeliveryQRPreviewView(APIView):
    """
    Public GET endpoint.

    Scanning a QR code only displays delivery information.
    It never confirms delivery.

    Only SHIPPED orders can be previewed.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, token):

        token_hash = hash_delivery_token(token)

        delivery_token = (
            WholesaleOrderDeliveryToken.objects
            .select_related("item__order")
            .filter(
                token_hash=token_hash,
                used_at__isnull=True,
                revoked_at__isnull=True,
            )
            .first()
        )

        if delivery_token is None:
            return Response(
                {
                    "detail": (
                        "This QR code is invalid, expired, "
                        "or already confirmed."
                    )
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        item = delivery_token.item
        order = item.order

        if order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            return Response(
                {
                    "detail": "This order has not been paid."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if order.status != WholesaleOrder.Status.SHIPPED:
            return Response(
                {
                    "detail": (
                        "This order must be shipped before "
                        "delivery confirmation is available."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        expected_quantity = item.shipped_quantity

        if not 1 <= delivery_token.unit_number <= expected_quantity:
            return Response(
                {
                    "detail": (
                        "This QR code does not match a valid "
                        "shipped product unit."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if item.delivered_quantity >= expected_quantity:
            return Response(
                {
                    "detail": (
                        "All units of this product "
                        "have already been confirmed."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({
            "valid": True,
            "order_number": str(order.order_number),
            "company_name": order.buyer_company_name,
            "product_name": item.product_name,
            "sku": item.sku,
            "color": item.color_name,
            "unit_number": delivery_token.unit_number,
            "ordered_quantity": item.quantity,
            "shipped_quantity": item.shipped_quantity,
            "delivered_quantity": item.delivered_quantity,
            "expected_quantity": expected_quantity,
            "order_status": order.status,
            "detail": (
                "Review the product details. "
                "Confirm receipt only after physically receiving "
                "this product unit."
            ),
        })

# ============================================================
# BUYER CONFIRMS DELIVERY
# ============================================================

# ============================================================
# BUYER CONFIRMS DELIVERY
# ============================================================

@method_decorator(csrf_protect, name="dispatch")
class BuyerDeliveryQRConfirmView(APIView):
    """
    Authenticated business buyer confirms receipt of one shipped unit.

    Important:
    - Scanning never confirms delivery.
    - Buyer must explicitly submit confirmation.
    - One QR token confirms exactly one unit.
    - Each QR token can only be consumed once.
    - Inventory is NOT deducted here.
    - Order becomes DELIVERED only after every shipped unit
      across all order items has been confirmed.
    """

    permission_classes = [
        IsAuthenticated,
        IsBusinessBuyer,
    ]

    @transaction.atomic
    def post(self, request, token):

        token_hash = hash_delivery_token(token)

        # ----------------------------------------------------
        # 1. Find token references before acquiring locks.
        # ----------------------------------------------------

        token_reference = (
            WholesaleOrderDeliveryToken.objects
            .filter(token_hash=token_hash)
            .values(
                "item_id",
                "item__order_id",
            )
            .first()
        )

        if token_reference is None:
            raise ValidationError({
                "detail": "This QR code is invalid."
            })

        # ----------------------------------------------------
        # 2. Lock order first.
        # ----------------------------------------------------

        order = (
            WholesaleOrder.objects
            .select_for_update()
            .get(pk=token_reference["item__order_id"])
        )

        # ----------------------------------------------------
        # 3. Lock product order item second.
        # ----------------------------------------------------

        item = (
            WholesaleOrderItem.objects
            .select_for_update()
            .get(
                pk=token_reference["item_id"],
                order_id=order.pk,
            )
        )

        # ----------------------------------------------------
        # 4. Lock QR token third.
        # ----------------------------------------------------

        delivery_token = (
            WholesaleOrderDeliveryToken.objects
            .select_for_update()
            .filter(
                token_hash=token_hash,
                item_id=item.pk,
            )
            .first()
        )

        if delivery_token is None:
            raise ValidationError({
                "detail": "This QR code is invalid."
            })

        # ----------------------------------------------------
        # 5. Verify buyer ownership.
        # ----------------------------------------------------

        buyer = request.user.business_buyer_account

        if order.buyer_id != buyer.pk:
            raise PermissionDenied(
                "You are not authorized to confirm delivery "
                "for this order."
            )

        # ----------------------------------------------------
        # 6. Verify token has not already been consumed.
        # ----------------------------------------------------

        if delivery_token.used_at is not None:
            raise ValidationError({
                "detail": (
                    "This QR code has already been confirmed."
                )
            })

        if delivery_token.revoked_at is not None:
            raise ValidationError({
                "detail": (
                    "This QR code has expired. "
                    "Ask the supplier for a valid label."
                )
            })

        # ----------------------------------------------------
        # 7. Verify payment and shipment.
        # ----------------------------------------------------

        if order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            raise ValidationError({
                "payment": "This order has not been paid."
            })

        if order.status != WholesaleOrder.Status.SHIPPED:
            raise ValidationError({
                "status": (
                    "Delivery can only be confirmed after "
                    "the supplier has shipped the order."
                )
            })

        # ----------------------------------------------------
        # 8. Verify this QR represents a valid shipped unit.
        # ----------------------------------------------------

        expected_quantity = item.shipped_quantity

        if not 1 <= delivery_token.unit_number <= expected_quantity:
            raise ValidationError({
                "detail": (
                    "This QR code does not match a valid "
                    "shipped product unit."
                )
            })

        if item.delivered_quantity >= expected_quantity:
            raise ValidationError({
                "detail": (
                    "All units of this product "
                    "have already been confirmed."
                )
            })

        now = timezone.now()

        # ----------------------------------------------------
        # 9. Consume this QR token.
        # ----------------------------------------------------

        delivery_token.used_at = now
        delivery_token.confirmed_by = request.user

        delivery_token.save(
            update_fields=[
                "used_at",
                "confirmed_by",
            ]
        )

        # ----------------------------------------------------
        # 10. Confirm exactly one product unit.
        # ----------------------------------------------------

        item.delivered_quantity += 1

        item.save(
            update_fields=["delivered_quantity"]
        )

        # ----------------------------------------------------
        # 11. Check all items against their shipped quantities.
        # ----------------------------------------------------

        remaining_items = WholesaleOrderItem.objects.filter(
            order=order,
            delivered_quantity__lt=F("shipped_quantity"),
        )

        all_items_delivered = not remaining_items.exists()

        # ----------------------------------------------------
        # 12. Mark order delivered only when everything is received.
        # ----------------------------------------------------

        if all_items_delivered:

            # Inventory was already deducted during shipment.
            # Never deduct inventory again here.

            record_order_status_change(
                order,
                WholesaleOrder.Status.DELIVERED,
                changed_by=request.user,
            )

            order.status = WholesaleOrder.Status.DELIVERED

            order.save(
                update_fields=[
                    "status",
                    "updated_at",
                ]
            )

            queue_buyer_order_event(
                order,
                BuyerWebhookEvent.EventType.DELIVERED,
                occurred_at=now,
            )

        # ----------------------------------------------------
        # 13. Return confirmation result.
        # ----------------------------------------------------

        return Response({
            "detail": "Delivery confirmed successfully.",
            "order_number": str(order.order_number),
            "product_name": item.product_name,
            "sku": item.sku,
            "unit_number": delivery_token.unit_number,
            "delivered_quantity": item.delivered_quantity,
            "ordered_quantity": item.quantity,
            "shipped_quantity": item.shipped_quantity,
            "expected_quantity": expected_quantity,
            "order_status": order.status,
            "order_delivered": all_items_delivered,
        })

class BuyerAPIDeliveryQRPreviewView(BuyerAPIBaseView, APIView):
    """
    API-key version of BuyerDeliveryQRPreviewView.
    Same validation logic; identifies the buyer via X-Buyer-API-Key.
    """
    throttle_scope = "buyer_api_orders"

    def get(self, request, token):
        token_hash = hash_delivery_token(token)
        delivery_token = (
            WholesaleOrderDeliveryToken.objects
            .select_related("item__order")
            .filter(
                token_hash=token_hash,
                used_at__isnull=True,
                revoked_at__isnull=True,
            )
            .first()
        )
        if delivery_token is None:
            return Response(
                {"detail": "This QR code is invalid, expired, or already confirmed."},
                status=status.HTTP_404_NOT_FOUND,
            )

        item = delivery_token.item
        order = item.order

        # Buyer can only preview tokens belonging to their own order
        if order.buyer_id != request.auth.pk:
            return Response(
                {"detail": "This QR code is not for your order."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            return Response(
                {"detail": "This order has not been paid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if order.status != WholesaleOrder.Status.SHIPPED:
            return Response(
                {"detail": "This order must be shipped before delivery confirmation."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        expected_quantity = item.shipped_quantity
        if not 1 <= delivery_token.unit_number <= expected_quantity:
            return Response(
                {"detail": "This QR code does not match a valid shipped unit."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({
            "valid": True,
            "order_number": str(order.order_number),
            "company_name": order.buyer_company_name,
            "product_name": item.product_name,
            "sku": item.sku,
            "color": item.color_name,
            "unit_number": delivery_token.unit_number,
            "ordered_quantity": item.quantity,
            "shipped_quantity": item.shipped_quantity,
            "delivered_quantity": item.delivered_quantity,
            "expected_quantity": expected_quantity,
            "order_status": order.status,
        })


class BuyerAPIDeliveryQRConfirmView(BuyerAPIBaseView, APIView):
    """
    API-key version of BuyerDeliveryQRConfirmView.
    Same transaction + locks; buyer is request.auth.
    """
    throttle_scope = "buyer_api_orders"

    @transaction.atomic
    def post(self, request, token):
        token_hash = hash_delivery_token(token)

        token_reference = (
            WholesaleOrderDeliveryToken.objects
            .filter(token_hash=token_hash)
            .values("item_id", "item__order_id")
            .first()
        )
        if token_reference is None:
            raise ValidationError({"detail": "This QR code is invalid."})

        order = (
            WholesaleOrder.objects
            .select_for_update()
            .get(pk=token_reference["item__order_id"])
        )

        item = (
            WholesaleOrderItem.objects
            .select_for_update()
            .get(pk=token_reference["item_id"], order_id=order.pk)
        )

        delivery_token = (
            WholesaleOrderDeliveryToken.objects
            .select_for_update()
            .filter(token_hash=token_hash, item_id=item.pk)
            .first()
        )
        if delivery_token is None:
            raise ValidationError({"detail": "This QR code is invalid."})
            buyer = request.auth
        if order.buyer_id != buyer.pk:
            return Response(
                {"detail": "You are not authorized to confirm delivery for this order."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if delivery_token.used_at is not None:
            raise ValidationError({"detail": "This QR code has already been confirmed."})
        if delivery_token.revoked_at is not None:
            raise ValidationError({"detail": "This QR code has expired."})

        if order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            raise ValidationError({"payment": "This order has not been paid."})
        if order.status != WholesaleOrder.Status.SHIPPED:
            raise ValidationError({
                "status": "Delivery can only be confirmed after the supplier has shipped the order."
            })

        expected_quantity = item.shipped_quantity
        if not 1 <= delivery_token.unit_number <= expected_quantity:
            raise ValidationError({"detail": "This QR code does not match a valid shipped unit."})
        if item.delivered_quantity >= expected_quantity:
            raise ValidationError({"detail": "All units of this product have already been confirmed."})

        now = timezone.now()

        delivery_token.used_at = now
        delivery_token.confirmed_by = buyer.user
        delivery_token.save(update_fields=["used_at", "confirmed_by"])

        item.delivered_quantity += 1
        item.save(update_fields=["delivered_quantity"])

        remaining_items = WholesaleOrderItem.objects.filter(
            order=order,
            delivered_quantity__lt=F("shipped_quantity"),
        )
        all_items_delivered = not remaining_items.exists()

        if all_items_delivered:
            record_order_status_change(
                order,
                WholesaleOrder.Status.DELIVERED,
                changed_by=buyer.user if buyer.user else None,
            )
            order.status = WholesaleOrder.Status.DELIVERED
            order.save(update_fields=["status", "updated_at"])

            queue_buyer_order_event(
                order,
                BuyerWebhookEvent.EventType.DELIVERED,
                occurred_at=now,
            )

        return Response({
            "detail": "Delivery confirmed successfully.",
            "order_number": str(order.order_number),
            "product_name": item.product_name,
            "sku": item.sku,
            "unit_number": delivery_token.unit_number,
            "delivered_quantity": item.delivered_quantity,
            "ordered_quantity": item.quantity,
            "shipped_quantity": item.shipped_quantity,
            "expected_quantity": expected_quantity,
            "order_status": order.status,
            "order_delivered": all_items_delivered,
        })
class BuyerOrderListCreateView(generics.ListAPIView):
    serializer_class = BuyerWholesaleOrderSerializer
    permission_classes = [IsBusinessBuyer]
    pagination_class = CatalogPagination

    def get_queryset(self):
        return (
            WholesaleOrder.objects.filter(
                buyer=self.request.user.business_buyer_account,
            )
            .prefetch_related("items")
            .order_by("-created_at")
        )

    @method_decorator(csrf_protect)
    def post(self, request):

        serializer = BuyerWholesaleOrderCreateSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        order = place_order_from_cart(
            request.user.business_buyer_account
        )

        return Response(
            BuyerWholesaleOrderSerializer(order).data,
            status=status.HTTP_201_CREATED,
        )


# ============================================================
# BUYER ORDER DETAIL
# ============================================================

class BuyerOrderDetailView(generics.RetrieveAPIView):
    serializer_class = BuyerWholesaleOrderSerializer

    permission_classes = [
        IsAuthenticated,
        IsBusinessBuyer,
    ]

    lookup_field = "order_number"

    def get_queryset(self):
        return (
            WholesaleOrder.objects.filter(
                buyer=self.request.user.business_buyer_account,
            )
            .prefetch_related("items")
        )


# ============================================================
# BUYER ORDER CANCELLATION
# ============================================================

@method_decorator(csrf_protect, name="dispatch")
class BuyerOrderCancelView(APIView):
    permission_classes = [
        IsAuthenticated,
        IsBusinessBuyer,
    ]

    def post(self, request, order_number):

        order = cancel_order_with_chapa(
            order_number,
            buyer=request.user.business_buyer_account,
        )

        return Response(
            BuyerWholesaleOrderSerializer(order).data
        )
