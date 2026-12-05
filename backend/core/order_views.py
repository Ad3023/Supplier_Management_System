from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .catalog_views import CatalogPagination
from .models import WholesaleOrder
from .order_serializers import (
    BuyerWholesaleOrderCreateSerializer,
    BuyerWholesaleOrderSerializer,
    SupplierWholesaleOrderSerializer,
    SupplierWholesaleOrderUpdateSerializer,
)
from .order_services import place_order_from_cart, ship_order_inventory
from .chapa_payments import cancel_order_with_chapa
from .permissions import IsBusinessBuyer, IsSupplierMember


class SupplierOrderListView(generics.ListAPIView):
    serializer_class = SupplierWholesaleOrderSerializer
    permission_classes = [IsSupplierMember]
    pagination_class = CatalogPagination
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["buyer_company_name", "buyer__email", "tracking_number"]
    ordering_fields = ["created_at", "total", "status", "payment_status"]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = WholesaleOrder.objects.select_related("buyer").prefetch_related("items")
        order_status = self.request.query_params.get("status")
        if order_status:
            if order_status not in WholesaleOrder.Status.values:
                raise ValidationError({"status": "Choose a valid order status."})
            queryset = queryset.filter(status=order_status)
        payment_status = self.request.query_params.get("payment_status")
        if payment_status:
            if payment_status not in WholesaleOrder.PaymentStatus.values:
                raise ValidationError({"payment_status": "Choose a valid payment status."})
            queryset = queryset.filter(payment_status=payment_status)
        return queryset


class SupplierOrderDetailView(APIView):
    permission_classes = [IsSupplierMember]

    def get_order(self, order_number, *, lock=False):
        queryset = WholesaleOrder.objects.select_related("buyer").prefetch_related("items")
        if lock:
            queryset = queryset.select_for_update()
        return get_object_or_404(queryset, order_number=order_number)

    def get(self, request, order_number):
        order = self.get_order(order_number)
        return Response(SupplierWholesaleOrderSerializer(order).data)

    @method_decorator(csrf_protect)
    @transaction.atomic
    def patch(self, request, order_number):
        order = self.get_order(order_number, lock=True)
        serializer = SupplierWholesaleOrderUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updates = serializer.validated_data
        next_status = updates.get("status")

        if next_status == WholesaleOrder.Status.CANCELLED:
            if set(updates) != {"status"}:
                raise ValidationError(
                    {"detail": "Cancel an unpaid order separately from tracking updates."}
                )
            order = cancel_order_with_chapa(order.order_number)
            return Response(SupplierWholesaleOrderSerializer(order).data)

        if order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            raise ValidationError(
                {"status": "Fulfillment is only available after backend-verified payment."}
            )

        allowed_transitions = {
            WholesaleOrder.Status.CONFIRMED: WholesaleOrder.Status.PROCESSING,
            WholesaleOrder.Status.PROCESSING: WholesaleOrder.Status.SHIPPED,
            WholesaleOrder.Status.SHIPPED: WholesaleOrder.Status.DELIVERED,
        }
        if next_status and next_status != order.status:
            if allowed_transitions.get(order.status) != next_status:
                raise ValidationError(
                    {"status": "That order status transition is not allowed."}
                )
        elif not next_status and order.status not in {
            WholesaleOrder.Status.PROCESSING,
            WholesaleOrder.Status.SHIPPED,
        }:
            raise ValidationError(
                {"tracking_number": "Tracking can only be updated during fulfillment."}
            )

        effective_status = next_status or order.status
        if (
            effective_status == WholesaleOrder.Status.SHIPPED
            and not updates.get("tracking_number", order.tracking_number)
        ):
            raise ValidationError(
                {"tracking_number": "Provide a tracking number before marking the order shipped."}
            )

        if (
            next_status == WholesaleOrder.Status.SHIPPED
            and order.status != WholesaleOrder.Status.SHIPPED
        ):
            ship_order_inventory(order)

        for field, value in updates.items():
            setattr(order, field, value)
        order.save(update_fields=[*updates, "updated_at"])
        return Response(SupplierWholesaleOrderSerializer(order).data)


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
        serializer = BuyerWholesaleOrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = place_order_from_cart(request.user.business_buyer_account)
        return Response(
            BuyerWholesaleOrderSerializer(order).data,
            status=status.HTTP_201_CREATED,
        )


class BuyerOrderDetailView(generics.RetrieveAPIView):
    serializer_class = BuyerWholesaleOrderSerializer
    permission_classes = [IsAuthenticated, IsBusinessBuyer]
    lookup_field = "order_number"

    def get_queryset(self):
        return (
            WholesaleOrder.objects.filter(
                buyer=self.request.user.business_buyer_account,
            )
            .prefetch_related("items")
        )


@method_decorator(csrf_protect, name="dispatch")
class BuyerOrderCancelView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessBuyer]

    def post(self, request, order_number):
        order = cancel_order_with_chapa(
            order_number,
            buyer=request.user.business_buyer_account,
        )
        return Response(BuyerWholesaleOrderSerializer(order).data)
