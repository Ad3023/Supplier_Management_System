
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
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
from .buyer_accounts import create_buyer_activation_token
from .buyer_credentials import issue_buyer_api_key
from .business_serializers import (
    BuyerDecisionSerializer,
    BuyerRegistrationResendSerializer,
    BuyerRegistrationStartSerializer,
    BuyerRegistrationVerifySerializer,
    BusinessBuyerSerializer,
)
from .buyer_registration import (
    BuyerRegistrationError,
    resend_buyer_registration_otp,
    start_buyer_registration,
    verify_buyer_registration,
)
from .email_verification import EmailDeliveryError
from .models import (
    AdminNotification,
    BusinessBuyer,
    BuyerRegistrationVerification,
    WholesaleOrder,
)
from .permissions import IsSupplierAdmin
from .roles import MAIN_SUPPLIER_ADMIN_ROLE, SUPPLIER_ADMIN_ROLE


User = get_user_model()


def get_supplier_admin_recipients():
    return User.objects.filter(
        Q(is_superuser=True)
        | Q(
            groups__name__in=[
                MAIN_SUPPLIER_ADMIN_ROLE,
                SUPPLIER_ADMIN_ROLE,
            ]
        ),
        is_active=True,
    ).distinct()


def create_buyer_registration_notifications(buyer):
    recipients = get_supplier_admin_recipients()

    notifications = [
        AdminNotification(
            recipient=recipient,
            buyer=buyer,
            title="New business buyer application",
            message=(
                f"{buyer.company_name} has submitted a business buyer "
                f"registration application. Contact person: {buyer.contact_name}."
            ),
            link="",
        )
        for recipient in recipients
    ]

    if notifications:
        AdminNotification.objects.bulk_create(notifications)


def build_buyer_activation_url(buyer, token):
    query = urlencode({
        "buyer_id": buyer.pk,
        "token": token,
    })

    frontend_url = settings.FRONTEND_BASE_URL.rstrip("/")

    return f"{frontend_url}/buyer/activate?{query}"


@method_decorator(csrf_protect, name="dispatch")
class BuyerRegistrationView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = BuyerRegistrationStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated = serializer.validated_data.copy()
        password = validated.pop("password")
        validated.pop("password_confirm")

        try:
            start_buyer_registration(validated, password)
        except BuyerRegistrationError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except EmailDeliveryError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "detail": (
                    "A verification code has been sent to your email. "
                    "Enter the code to complete your application."
                ),
                "email": validated["email"],
            },
            status=status.HTTP_200_OK,
        )


@method_decorator(csrf_protect, name="dispatch")
class BuyerRegistrationVerifyView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = BuyerRegistrationVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            buyer = verify_buyer_registration(
                serializer.validated_data["email"],
                serializer.validated_data["otp"],
            )
        except BuyerRegistrationError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        create_buyer_registration_notifications(buyer)

        return Response(
            {
                "buyer": BusinessBuyerSerializer(buyer).data,
                "detail": (
                    "Your email has been verified and your business buyer "
                    "application has been submitted. It is awaiting admin review."
                ),
            },
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_protect, name="dispatch")
class BuyerRegistrationResendView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = BuyerRegistrationResendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            resend_buyer_registration_otp(
                serializer.validated_data["email"]
            )
        except BuyerRegistrationError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except EmailDeliveryError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {"detail": "A new verification code has been sent."},
            status=status.HTTP_200_OK,
        )


class BusinessBuyerListView(generics.ListAPIView):
    serializer_class = BusinessBuyerSerializer
    permission_classes = [IsSupplierAdmin]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = [
        "company_name",
        "registration_number",
        "contact_name",
        "email",
    ]
    ordering_fields = ["company_name", "status", "created_at"]
    ordering = ["company_name"]

    def get_queryset(self):
        queryset = BusinessBuyer.objects.all()

        buyer_status = self.request.query_params.get("status")

        if buyer_status:
            valid_statuses = BusinessBuyer.Status.values

            if buyer_status not in valid_statuses:
                raise ValidationError({
                    "status": "Choose a valid buyer status."
                })

            queryset = queryset.filter(status=buyer_status)

        return queryset


@method_decorator(csrf_protect, name="dispatch")
class BusinessBuyerDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = BusinessBuyerSerializer
    permission_classes = [IsSupplierAdmin]
    queryset = BusinessBuyer.objects.all()
    lookup_url_kwarg = "buyer_id"

    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        buyer = get_object_or_404(
            BusinessBuyer.objects.select_for_update(),
            pk=kwargs["buyer_id"],
        )

        if WholesaleOrder.objects.filter(buyer=buyer).exists():
            return Response(
                {
                    "detail": (
                        "This buyer cannot be deleted because purchase "
                        "orders are linked to this account. Suspend the "
                        "buyer instead to preserve order history."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        buyer_user = buyer.user

        BuyerRegistrationVerification.objects.filter(
            email__iexact=buyer.email
        ).delete()

        buyer.delete()

        if buyer_user is not None:
            buyer_user.delete()

        return Response(
            {"detail": "Buyer and linked account deleted successfully."},
            status=status.HTTP_200_OK,
        )


@method_decorator(csrf_protect, name="dispatch")
class BusinessBuyerReviewView(APIView):
    permission_classes = [IsSupplierAdmin]

    @transaction.atomic
    def post(self, request, buyer_id):
        buyer = get_object_or_404(
            BusinessBuyer.objects.select_for_update(),
            pk=buyer_id,
        )

        serializer = BuyerDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        decision = serializer.validated_data["status"]
        rejection_reason = serializer.validated_data.get(
            "rejection_reason",
            "",
        )

        allowed_transitions = {
            BusinessBuyer.Status.PENDING: {
                BusinessBuyer.Status.APPROVED,
                BusinessBuyer.Status.REJECTED,
            },
            BusinessBuyer.Status.APPROVED: {
                BusinessBuyer.Status.SUSPENDED,
            },
            BusinessBuyer.Status.SUSPENDED: {
                BusinessBuyer.Status.APPROVED,
            },
            BusinessBuyer.Status.REJECTED: set(),
        }

        if decision not in allowed_transitions.get(buyer.status, set()):
            raise ValidationError({
                "status": "That buyer status transition is not allowed."
            })

        api_key = None
        activation_url = None

        if decision == BusinessBuyer.Status.APPROVED:
            if (
                not buyer.user_id
                and User.objects.filter(email__iexact=buyer.email).exists()
            ):
                raise ValidationError({
                    "email": (
                        "This email belongs to another account. Update the buyer "
                        "contact email before approving the application."
                    )
                })

            api_key = issue_buyer_api_key(buyer)

            # A previous rejection reason must not remain after approval.
            buyer.rejection_reason = ""

            if not buyer.user_id:
                activation_token = create_buyer_activation_token(buyer)
                activation_url = build_buyer_activation_url(
                    buyer,
                    activation_token,
                )

        elif decision == BusinessBuyer.Status.REJECTED:
            buyer.rejection_reason = rejection_reason

            # Revoke credentials and any outstanding activation link.
            buyer.api_key_prefix = None
            buyer.api_key_hash = ""
            buyer.activation_token_hash = ""
            buyer.activation_token_expires_at = None

        elif decision == BusinessBuyer.Status.SUSPENDED:
            # Revoke credentials and any outstanding activation link.
            buyer.api_key_prefix = None
            buyer.api_key_hash = ""
            buyer.activation_token_hash = ""
            buyer.activation_token_expires_at = None

        buyer.status = decision
        buyer.reviewed_by = request.user
        buyer.reviewed_at = timezone.now()

        buyer.save()

        response_data = {
            "buyer": BusinessBuyerSerializer(buyer).data,
            "api_key": api_key,
            "activation_url": activation_url,
        }

        if activation_url:
            response_data["detail"] = (
                "Buyer approved successfully. Copy the activation link "
                "and share it securely with the buyer. It expires in 24 hours."
            )
        elif decision == BusinessBuyer.Status.REJECTED:
            response_data["detail"] = (
                "Buyer application rejected successfully. "
                "The rejection reason has been saved."
            )
        elif decision == BusinessBuyer.Status.SUSPENDED:
            response_data["detail"] = (
                "Buyer suspended successfully. Existing credentials "
                "and activation links have been revoked."
            )
        else:
            response_data["detail"] = "Buyer status updated successfully."

        return Response(response_data)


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

        buyer.save(
            update_fields=[
                "api_key_prefix",
                "api_key_hash",
                "api_key_last_rotated_at",
            ]
        )

        return Response({
            "buyer": BusinessBuyerSerializer(buyer).data,
            "api_key": api_key,
        })


class BuyerIntegrationIdentityView(APIView):
    authentication_classes = [BuyerAPIKeyAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        buyer = request.user.buyer

        return Response({
            "buyer_id": buyer.pk,
            "company_name": buyer.company_name,
            "status": buyer.status,
        })
