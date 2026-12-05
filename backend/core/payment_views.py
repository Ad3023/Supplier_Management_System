import json

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .chapa_payments import (
    initialize_chapa_payment,
    valid_chapa_webhook_signature,
    verify_chapa_payment,
)
from .models import WholesalePayment
from .permissions import IsBusinessBuyer


def payment_status_response(payment):
    return {
        "transaction_status": payment.status,
        "payment_status": payment.order.payment_status,
        "order_status": payment.order.status,
    }


@method_decorator(csrf_protect, name="dispatch")
class BuyerOrderPaymentInitializeView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessBuyer]

    def post(self, request, order_number):
        return Response(
            initialize_chapa_payment(
                order_number,
                request.user.business_buyer_account,
            )
        )


@method_decorator(csrf_protect, name="dispatch")
class BuyerOrderPaymentVerifyView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessBuyer]

    def post(self, request, order_number):
        payment = verify_chapa_payment(
            order_number,
            buyer=request.user.business_buyer_account,
        )
        return Response(payment_status_response(payment))


@method_decorator(csrf_exempt, name="dispatch")
class ChapaCallbackView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        tx_ref = request.query_params.get("trx_ref") or request.query_params.get("tx_ref")
        if not tx_ref and request.body:
            try:
                body = json.loads(request.body)
            except (json.JSONDecodeError, UnicodeDecodeError):
                body = {}
            if isinstance(body, dict):
                tx_ref = body.get("trx_ref") or body.get("tx_ref")
        if not isinstance(tx_ref, str) or not tx_ref:
            return Response({"detail": "Missing Chapa transaction reference."}, status=400)

        payment = (
            WholesalePayment.objects.select_related("order")
            .filter(tx_ref=tx_ref)
            .first()
        )
        if payment is None:
            return Response({"detail": "Unknown Chapa transaction reference."}, status=404)
        payment = verify_chapa_payment(
            payment.order.order_number,
            tx_ref=tx_ref,
        )
        return Response(payment_status_response(payment))


@method_decorator(csrf_exempt, name="dispatch")
class ChapaWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        if not valid_chapa_webhook_signature(request.body, request.headers):
            return Response({"detail": "Invalid Chapa webhook signature."}, status=403)
        event = request.data
        if not isinstance(event, dict):
            return Response({"detail": "Invalid Chapa webhook payload."}, status=400)
        tx_ref = event.get("tx_ref")
        if not isinstance(tx_ref, str) or not tx_ref:
            return Response({"detail": "Missing Chapa transaction reference."}, status=400)

        payment = (
            WholesalePayment.objects.select_related("order")
            .filter(tx_ref=tx_ref)
            .first()
        )
        if payment is None:
            return Response({"detail": "Event acknowledged."})
        payment = verify_chapa_payment(
            payment.order.order_number,
            tx_ref=tx_ref,
        )
        return Response(payment_status_response(payment))
