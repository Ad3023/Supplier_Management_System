
import hashlib
import secrets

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
    """
    Store only the SHA-256 hash of the delivery token.
    The original token is returned only when generating a QR label.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_delivery_labels(item):
    """
    Create replacement QR labels for units that have not yet
    been confirmed by the buyer.

    Previously confirmed unit numbers are never reissued.
    """
    confirmed_unit_numbers = set(
        WholesaleOrderDeliveryToken.objects.filter(
            item=item,
            used_at__isnull=False,
        ).values_list("unit_number", flat=True)
    )

    labels = []

    for unit_number in range(1, item.shipped_quantity + 1):
        if unit_number in confirmed_unit_numbers:
            continue

        token = secrets.token_urlsafe(32)

        WholesaleOrderDeliveryToken.objects.create(
            item=item,
            unit_number=unit_number,
            token_hash=hash_delivery_token(token),
        )

        labels.append({
            "unit_number": unit_number,
            "product_name": item.product_name,
            "sku": item.sku,
            "color": item.color_name,
            "token": token,
        })

    return labels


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
# ============================================================

@method_decorator(csrf_protect, name="dispatch")
class SupplierOrderShipWithQRView(APIView):
    permission_classes = [IsSupplierMember]

    @transaction.atomic
    def post(self, request, order_number):
        order = get_object_or_404(
            WholesaleOrder.objects.select_for_update().select_related("buyer"),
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

            # Deduct inventory exactly once.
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

                item.save(
                    update_fields=["shipped_quantity"]
                )

            # Record the shipment history before changing status.
            record_order_status_change(
                order,
                WholesaleOrder.Status.SHIPPED,
                changed_by=request.user,
            )

            order.status = WholesaleOrder.Status.SHIPPED

            order.save(
                update_fields=["status", "updated_at"]
            )

            # Notify the buyer's webhook.
            queue_buyer_order_event(
                order,
                BuyerWebhookEvent.EventType.SHIPPED,
            )

        else:
            # Reprint/reissue only:
            # do not deduct inventory or change shipment status.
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

        # Revoke all outstanding labels before generating replacements.
        now = timezone.now()

        for item in items:
            WholesaleOrderDeliveryToken.objects.filter(
                item=item,
                used_at__isnull=True,
                revoked_at__isnull=True,
            ).update(
                revoked_at=now
            )

        labels = []

        for item in items:
            labels.extend(
                create_delivery_labels(item)
            )

        return Response({
            "detail": "Shipment QR labels generated successfully.",
            "order_number": str(order.order_number),
            "status": order.status,
            "labels": labels,
        })


# ============================================================
# BUYER QR PREVIEW
# ============================================================

class BuyerDeliveryQRPreviewView(APIView):
    """
    Public GET endpoint.

    Opening or scanning a QR code never confirms delivery.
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

        if order.status != WholesaleOrder.Status.SHIPPED:
            return Response(
                {
                    "detail": (
                        "This order is not awaiting delivery confirmation."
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
            "detail": (
                "Review the product and confirm receipt "
                "only after receiving it."
            ),
        })


# ============================================================
# BUYER CONFIRMS DELIVERY
# ============================================================

@method_decorator(csrf_protect, name="dispatch")
class BuyerDeliveryQRConfirmView(APIView):
    permission_classes = [
        IsAuthenticated,
        IsBusinessBuyer,
    ]

    @transaction.atomic
    def post(self, request, token):
        token_hash = hash_delivery_token(token)

        # Read IDs first without locking. The actual locks below
        # always follow the shipment/reissue lock order.
        token_reference = (
            WholesaleOrderDeliveryToken.objects
            .filter(token_hash=token_hash)
            .values("item_id", "item__order_id")
            .first()
        )

        if token_reference is None:
            raise ValidationError({
                "detail": "This QR code is invalid."
            })

        # Lock order first, matching shipment and QR reissue.
        order = (
            WholesaleOrder.objects
            .select_for_update()
            .get(pk=token_reference["item__order_id"])
        )

        # Then lock the item.
        item = (
            WholesaleOrderItem.objects
            .select_for_update()
            .get(
                pk=token_reference["item_id"],
                order_id=order.pk,
            )
        )

        # Finally lock and re-read the token. This catches a token
        # revoked by a concurrent QR reissue while we waited.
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

        # Verify that the logged-in buyer owns this order.
        buyer = request.user.business_buyer_account

        if order.buyer_id != buyer.pk:
            raise PermissionDenied(
                "You are not authorized to confirm delivery for this order."
            )

        if delivery_token.used_at is not None:
            raise ValidationError({
                "detail": "This QR code has already been confirmed."
            })

        if delivery_token.revoked_at is not None:
            raise ValidationError({
                "detail": (
                    "This QR code has expired. "
                    "Ask the supplier for a new label."
                )
            })

        if order.status != WholesaleOrder.Status.SHIPPED:
            raise ValidationError({
                "status": (
                    "This order is not awaiting delivery confirmation."
                )
            })

        if item.delivered_quantity >= item.shipped_quantity:
            raise ValidationError({
                "detail": (
                    "All shipped units of this product "
                    "have already been confirmed."
                )
            })

        now = timezone.now()

        # Consume this unique QR token.
        delivery_token.used_at = now
        delivery_token.confirmed_by = request.user
        delivery_token.save(
            update_fields=["used_at", "confirmed_by"]
        )

        # Count exactly one delivered unit.
        item.delivered_quantity += 1
        item.save(update_fields=["delivered_quantity"])

        # Check every item in the order.
        remaining_items = WholesaleOrderItem.objects.filter(
            order=order,
            delivered_quantity__lt=F("shipped_quantity"),
        )

        all_items_delivered = not remaining_items.exists()

        # Complete the order only after every shipped unit
        # has been explicitly confirmed.
        if all_items_delivered:
            record_order_status_change(
                order,
                WholesaleOrder.Status.DELIVERED,
                changed_by=request.user,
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
            "delivered_quantity": item.delivered_quantity,
            "shipped_quantity": item.shipped_quantity,
            "order_status": order.status,
            "order_delivered": all_items_delivered,
        })

# ============================================================
# BUYER ORDER LIST AND CREATE
# ============================================================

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
