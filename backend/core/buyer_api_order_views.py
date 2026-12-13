from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .buyer_api_views import BuyerAPIBaseView
from .chapa_payments import (
    cancel_order_with_chapa,
    initialize_chapa_payment,
    verify_chapa_payment,
)
from .models import WholesaleOrder, WholesaleOrderStatusHistory
from .order_serializers import (
    API_ORDER_STATUS,
    BuyerAPIOrderStatusHistorySerializer,
    BuyerAPIOrderCreateSerializer,
    BuyerAPIWholesaleOrderSerializer,
    BuyerWholesaleOrderCreateSerializer,
)
from .order_services import place_order_from_api, place_order_from_cart
from .payment_views import payment_status_response


class BuyerAPIOrderListCreateView(BuyerAPIBaseView, generics.ListAPIView):
    serializer_class = BuyerAPIWholesaleOrderSerializer
    throttle_scope = "buyer_api_orders"

    def get_queryset(self):
        return (
            WholesaleOrder.objects.filter(buyer=self.request.auth)
            .prefetch_related("items", "status_history")
            .order_by("-created_at")
        )

    def post(self, request):
        if request.data:
            serializer = BuyerAPIOrderCreateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)

            order, created = place_order_from_api(
                request.auth,
                serializer.validated_data["buyer_reference"],
                serializer.validated_data["items"],
            )

            return Response(
                BuyerAPIWholesaleOrderSerializer(order).data,
                status=(
                    status.HTTP_201_CREATED
                    if created
                    else status.HTTP_200_OK
                ),
            )

        serializer = BuyerWholesaleOrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        order = place_order_from_cart(request.auth)

        return Response(
            BuyerAPIWholesaleOrderSerializer(order).data,
            status=status.HTTP_201_CREATED,
        )


class BuyerAPIOrderDetailView(BuyerAPIBaseView, generics.RetrieveAPIView):
    serializer_class = BuyerAPIWholesaleOrderSerializer
    lookup_field = "order_number"

    def get_queryset(self):
        return (
            WholesaleOrder.objects.filter(buyer=self.request.auth)
            .prefetch_related("items", "status_history")
        )


class BuyerAPIOrderStatusView(BuyerAPIBaseView, APIView):
    throttle_scope = "buyer_api_orders"

    def get(self, request, order_number):
        order = get_object_or_404(
            WholesaleOrder.objects.filter(buyer=request.auth),
            order_number=order_number,
        )
        return Response({
            "supplier_order_id": str(order.order_number),
            "status": API_ORDER_STATUS[order.status],
            "updated_at": order.updated_at,
        })


class BuyerAPIOrderHistoryView(
    BuyerAPIBaseView,
    generics.ListAPIView,
):
    serializer_class = BuyerAPIOrderStatusHistorySerializer
    throttle_scope = "buyer_api_orders"

    def get_queryset(self):
        order = get_object_or_404(
            WholesaleOrder.objects.filter(buyer=self.request.auth),
            order_number=self.kwargs["order_number"],
        )
        return WholesaleOrderStatusHistory.objects.filter(order=order)


class BuyerAPIOrderDeliveryView(BuyerAPIBaseView, APIView):
    throttle_scope = "buyer_api_orders"

    def get(self, request, order_number):
        order = get_object_or_404(
            WholesaleOrder.objects.filter(buyer=request.auth)
            .select_related("buyer")
            .prefetch_related("items", "status_history"),
            order_number=order_number,
        )
        delivered_history = order.status_history.filter(
            to_status=WholesaleOrder.Status.DELIVERED,
        ).first()
        return Response({
            "supplier_order_id": str(order.order_number),
            "buyer_id": order.buyer_id,
            "status": API_ORDER_STATUS[order.status],
            "tracking_carrier": order.tracking_carrier,
            "tracking_number": order.tracking_number,
            "delivery_timestamp": (
                delivered_history.created_at if delivered_history else None
            ),
            "items": [
                {
                    "supplier_product_id": item.product_id,
                    "supplier_variant_id": item.color_id,
                    "sku": item.sku,
                    "variant_sku": item.variant_sku,
                    "ordered_quantity": item.quantity,
                    "shipped_quantity": item.shipped_quantity,
                    "delivered_quantity": item.delivered_quantity,
                }
                for item in order.items.all()
            ],
        })


class BuyerAPIOrderCancelView(BuyerAPIBaseView, APIView):
    throttle_scope = "buyer_api_orders"

    def post(self, request, order_number):
        order = cancel_order_with_chapa(
            order_number,
            buyer=request.auth,
        )
        return Response(BuyerAPIWholesaleOrderSerializer(order).data)


class BuyerAPIOrderPaymentInitializeView(BuyerAPIBaseView, APIView):
    throttle_scope = "buyer_api_orders"

    def post(self, request, order_number):
        result = initialize_chapa_payment(
            order_number,
            request.auth,
        )
        return Response(result)


class BuyerAPIOrderPaymentVerifyView(BuyerAPIBaseView, APIView):
    throttle_scope = "buyer_api_orders"

    def post(self, request, order_number):
        payment = verify_chapa_payment(
            order_number,
            buyer=request.auth,
        )
        response = payment_status_response(payment)
        response["order_status"] = API_ORDER_STATUS[payment.order.status]
        return Response(response)
