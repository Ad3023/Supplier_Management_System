import hashlib
import logging
import secrets
import smtplib
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .email_verification import (
    EmailDeliveryError,
    is_email_verified,
    send_verification_code,
    verify_email_code,
)
from .models import SupplierInvitation
from .permissions import IsMainSupplierAdmin, IsSupplierMember
from .roles import SUPPLIER_ADMIN_ROLE, SUPPLIER_ROLE_NAMES
from .serializers import (
    EmailVerificationConfirmSerializer,
    EmailVerificationRequestSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    SupplierInvitationAcceptSerializer,
    SupplierInvitationCreateSerializer,
    UserAccountSerializer,
)

User = get_user_model()
logger = logging.getLogger(__name__)


@ensure_csrf_cookie
@require_GET
def csrf_cookie(request):
    return JsonResponse({"csrfToken": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        return Response(
            {"detail": "Supplier accounts are invitation-only."},
            status=status.HTTP_403_FORBIDDEN,
        )


@method_decorator(csrf_protect, name="dispatch")
class SupplierInvitationCreateView(APIView):
    permission_classes = [IsMainSupplierAdmin]

    def post(self, request):
        serializer = SupplierInvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = timezone.now() + timedelta(days=2)
        invitation_url = (
            f"{settings.FRONTEND_BASE_URL}/supplier/accept-invitation"
            f"#token={raw_token}"
        )

        try:
            with transaction.atomic():
                if User.objects.filter(email__iexact=email).exists():
                    return Response(
                        {"detail": "An account already uses this email. Ask the user to sign in."},
                        status=status.HTTP_409_CONFLICT,
                    )
                invitation, _ = SupplierInvitation.objects.select_for_update().get_or_create(
                    email=email,
                    defaults={
                        "invited_by": request.user,
                        "token_hash": token_hash,
                        "expires_at": expires_at,
                    },
                )
                invitation.invited_by = request.user
                invitation.token_hash = token_hash
                invitation.expires_at = expires_at
                invitation.accepted_at = None
                invitation.save(
                    update_fields=(
                        "invited_by",
                        "token_hash",
                        "expires_at",
                        "accepted_at",
                        "updated_at",
                    )
                )
                sent_count = send_mail(
                    "Supplier Management staff invitation",
                    (
                        "You have been invited to join the supplier workspace as supplier staff.\n\n"
                        f"Accept your invitation within 48 hours:\n{invitation_url}\n\n"
                        "After accepting, verify your email before signing in. "
                        "Do not forward this invitation."
                    ),
                    settings.DEFAULT_FROM_EMAIL,
                    [email],
                    fail_silently=False,
                )
                if sent_count != 1:
                    raise EmailDeliveryError("The invitation was not accepted by the email backend.")
        except IntegrityError:
            return Response(
                {"detail": "An invitation for this email was created concurrently. Please retry."},
                status=status.HTTP_409_CONFLICT,
            )
        except (EmailDeliveryError, OSError, smtplib.SMTPException):
            return Response(
                {"detail": "The invitation email could not be sent. Please try again later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {"detail": "Staff invitation sent."},
            status=status.HTTP_202_ACCEPTED,
        )


@method_decorator(csrf_protect, name="dispatch")
class SupplierInvitationAcceptView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SupplierInvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = serializer.save()
        except (EmailDeliveryError, OSError, smtplib.SMTPException):
            return Response(
                {"detail": "The verification email could not be sent. Please try again later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "detail": "Invitation accepted. Verify your email before signing in.",
                "email": user.email,
            },
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = User.objects.filter(email__iexact=serializer.validated_data["email"]).first()
        user = (
            authenticate(
                request=request,
                username=account.get_username(),
                password=serializer.validated_data["password"],
            )
            if account
            else None
        )
        if user is None or (
            not user.is_superuser
            and not user.groups.filter(name__in=SUPPLIER_ROLE_NAMES).exists()
        ):
            raise AuthenticationFailed("Invalid email or password.")
        if not is_email_verified(user):
            raise AuthenticationFailed(
                "Verify your email before signing in. Check your inbox or request a new verification code."
            )
        login(request, user)
        return Response({"user": UserAccountSerializer(user).data})


@method_decorator(csrf_protect, name="dispatch")
class LogoutView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response({"detail": "Logged out."})


class CurrentUserView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not request.user.is_authenticated:
            return Response({"user": None})
        return Response({"user": UserAccountSerializer(request.user).data})


class ProtectedView(APIView):
    permission_classes = [IsSupplierMember]

    def get(self, request):
        return Response({"detail": "Authenticated supplier access granted."})


@method_decorator(csrf_protect, name="dispatch")
class EmailVerificationRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = EmailVerificationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        user = (
            User.objects.filter(email__iexact=email, is_active=True)
            .filter(Q(groups__name__in=SUPPLIER_ROLE_NAMES) | Q(is_superuser=True))
            .distinct()
            .first()
        )
        try:
            if user and not is_email_verified(user):
                send_verification_code(user)
        except (EmailDeliveryError, OSError, smtplib.SMTPException):
            logger.exception("Could not resend supplier email verification.")
            return Response(
                {"detail": "We could not send the verification email. Please try again later."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "detail": (
                    "If an unverified supplier account exists for that email, "
                    "a verification code has been sent."
                )
            },
            status=status.HTTP_202_ACCEPTED,
        )


@method_decorator(csrf_protect, name="dispatch")
class EmailVerificationConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        serializer = EmailVerificationConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        user = (
            User.objects.filter(email__iexact=email, is_active=True)
            .filter(Q(groups__name__in=SUPPLIER_ROLE_NAMES) | Q(is_superuser=True))
            .distinct()
            .first()
        )
        if not user or not verify_email_code(user.pk, serializer.validated_data["otp"]):
            return Response(
                {"detail": "This verification code is invalid or expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"detail": "Email verified. You can now sign in."})


@method_decorator(csrf_protect, name="dispatch")
class PasswordResetRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset_request"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if (
            not settings.DEBUG
            and settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
            and not all(
                (
                    settings.EMAIL_HOST,
                    settings.EMAIL_HOST_USER,
                    settings.EMAIL_HOST_PASSWORD,
                    settings.DEFAULT_FROM_EMAIL,
                )
            )
        ):
            logger.error("Password reset email delivery is not configured.")
            return Response(
                {"detail": "Password reset is temporarily unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        email = serializer.validated_data["email"].strip()
        users = User.objects.filter(
            email__iexact=email,
            is_active=True,
            groups__name__in=SUPPLIER_ROLE_NAMES,
            supplier_email_verification__verified_at__isnull=False,
            supplier_email_verification__verified_email__iexact=email,
        ).distinct()

        for user in users:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            fragment = urlencode({"uid": uid, "token": token})
            reset_url = f"{settings.FRONTEND_BASE_URL}/reset-password#{fragment}"
            try:
                sent_count = send_mail(
                    "Reset your Supplier Management password",
                    f"Use this link to reset your password:\n\n{reset_url}\n",
                    settings.DEFAULT_FROM_EMAIL,
                    [user.email],
                    fail_silently=False,
                )
                if sent_count != 1:
                    raise EmailDeliveryError(
                        "The password reset email was not accepted by the email backend."
                    )
            except (EmailDeliveryError, OSError, smtplib.SMTPException) as error:
                logger.warning(
                    "Password reset email delivery failed (error type: %s).",
                    type(error).__name__,
                )

        return Response(
            {
                "detail": (
                    "If an eligible account exists, reset instructions may arrive by email. "
                    "Check your spam folder; this response does not confirm delivery."
                )
            },
            status=status.HTTP_202_ACCEPTED,
        )


@method_decorator(csrf_protect, name="dispatch")
class PasswordResetConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset_confirm"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        return Response({"detail": "Password has been reset."})


