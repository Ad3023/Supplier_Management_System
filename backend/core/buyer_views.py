import logging
import smtplib

from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .buyer_authentication import BuyerAPIKeyAuthentication
from .buyer_accounts import (
    create_buyer_activation_token,
    send_buyer_activation_email,
)
from .buyer_credentials import issue_buyer_api_key
from .business_serializers import (
    BuyerDecisionSerializer,
    BusinessBuyerRegistrationSerializer,
    BusinessBuyerSerializer,
)
from .email_verification import EmailDeliveryError
from .models import BusinessBuyer
from .permissions import IsSupplierAdmin

logger = logging.getLogger(__name__)
User = get_user_model()


@method_decorator(csrf_protect, name="dispatch")
class BuyerRegistrationView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = BusinessBuyerRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        buyer = serializer.save()
        return Response(
            {"buyer": BusinessBuyerSerializer(buyer).data},
            status=status.HTTP_201_CREATED,
        )


class BusinessBuyerListView(generics.ListAPIView):
    serializer_class = BusinessBuyerSerializer
    permission_classes = [IsSupplierAdmin]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["company_name", "registration_number", "contact_name", "email"]
    ordering_fields = ["company_name", "status", "created_at"]
    ordering = ["company_name"]

    def get_queryset(self):
        queryset = BusinessBuyer.objects.all()
        buyer_status = self.request.query_params.get("status")
        if buyer_status:
            valid_statuses = BusinessBuyer.Status.values
            if buyer_status not in valid_statuses:
                raise ValidationError({"status": "Choose a valid buyer status."})
            queryset = queryset.filter(status=buyer_status)
        return queryset


class BusinessBuyerDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = BusinessBuyerSerializer
    permission_classes = [IsSupplierAdmin]
    queryset = BusinessBuyer.objects.all()
    lookup_url_kwarg = "buyer_id"


@method_decorator(csrf_protect, name="dispatch")
class BusinessBuyerReviewView(APIView):
    permission_classes = [IsSupplierAdmin]

    @transaction.atomic
    def post(self, request, buyer_id):
        buyer = get_object_or_404(BusinessBuyer.objects.select_for_update(), pk=buyer_id)
        serializer = BuyerDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["status"]

        allowed_transitions = {
            BusinessBuyer.Status.PENDING: {
                BusinessBuyer.Status.APPROVED,
                BusinessBuyer.Status.REJECTED,
            },
            BusinessBuyer.Status.APPROVED: {BusinessBuyer.Status.SUSPENDED},
            BusinessBuyer.Status.SUSPENDED: {BusinessBuyer.Status.APPROVED},
            BusinessBuyer.Status.REJECTED: set(),
        }
        if decision not in allowed_transitions.get(buyer.status, set()):
            raise ValidationError({"status": "That buyer status transition is not allowed."})

        api_key = None
        activation_token = None
        if decision == BusinessBuyer.Status.APPROVED:
            if (
                not buyer.user_id
                and User.objects.filter(email__iexact=buyer.email).exists()
            ):
                raise ValidationError(
                    {
                        "email": (
                            "This email belongs to another account. Update the buyer "
                            "contact email before approving the application."
                        )
                    }
                )
            api_key = issue_buyer_api_key(buyer)
            if not buyer.user_id:
                activation_token = create_buyer_activation_token(buyer)
        elif decision in {BusinessBuyer.Status.REJECTED, BusinessBuyer.Status.SUSPENDED}:
            buyer.api_key_prefix = None
            buyer.api_key_hash = ""
            buyer.activation_token_hash = ""
            buyer.activation_token_expires_at = None

        buyer.status = decision
        buyer.reviewed_by = request.user
        buyer.reviewed_at = timezone.now()
        buyer.save()
        if activation_token:
            try:
                send_buyer_activation_email(buyer, activation_token)
            except (EmailDeliveryError, OSError, smtplib.SMTPException):
                logger.exception("Could not send business buyer activation email.")
                transaction.set_rollback(True)
                return Response(
                    {
                        "detail": (
                            "The buyer account activation email could not be sent. "
                            "Approval was not saved; please try again later."
                        )
                    },
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
        return Response(
            {
                "buyer": BusinessBuyerSerializer(buyer).data,
                "api_key": api_key,
            }
        )


@method_decorator(csrf_protect, name="dispatch")
class BusinessBuyerRotateKeyView(APIView):
    permission_classes = [IsSupplierAdmin]

    @transaction.atomic
    def post(self, request, buyer_id):
        buyer = get_object_or_404(
            BusinessBuyer.objects.select_for_update(),
            pk=buyer_id,
            status=BusinessBuyer.Status.APPROVED,
        )
        api_key = issue_buyer_api_key(buyer)
        buyer.save(update_fields=["api_key_prefix", "api_key_hash", "api_key_last_rotated_at"])
        return Response({"buyer": BusinessBuyerSerializer(buyer).data, "api_key": api_key})


class BuyerIntegrationIdentityView(APIView):
    authentication_classes = [BuyerAPIKeyAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        buyer = request.user.buyer
        return Response(
            {
                "buyer_id": buyer.pk,
                "company_name": buyer.company_name,
                "status": buyer.status,
            }
        )
