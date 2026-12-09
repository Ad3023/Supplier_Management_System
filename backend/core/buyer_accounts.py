
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.mail import send_mail
from django.utils import timezone

from .email_verification import EmailDeliveryError


BUYER_ACTIVATION_LIFETIME = timedelta(hours=24)


def create_buyer_activation_token(buyer):
    token = secrets.token_urlsafe(32)

    buyer.activation_token_hash = make_password(token)
    buyer.activation_token_expires_at = (
        timezone.now() + BUYER_ACTIVATION_LIFETIME
    )

    return token


def send_buyer_activation_email(buyer, token):
    query = urlencode({
        "buyer_id": buyer.pk,
        "token": token,
    })

    activation_url = (
        f"{settings.FRONTEND_BASE_URL}/buyer/activate?{query}"
    )

    email_text = (
        f"Hello {buyer.contact_name},\n\n"
        f"Your business account for {buyer.company_name} has been approved. "
        "Use the link below to set your password and sign in:\n\n"
        f"{activation_url}\n\n"
        "This link expires in 24 hours. If you did not request a buyer "
        "account, contact the supplier.\n"
    )

    try:
        sent = send_mail(
            subject="Activate your wholesale buyer account",
            message=email_text,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[buyer.email],
            fail_silently=False,
        )

        if sent != 1:
            raise EmailDeliveryError(
                "Buyer activation email was not successfully sent."
            )

    except EmailDeliveryError:
        raise

    except Exception as error:
        raise EmailDeliveryError(
            f"Buyer activation email failed: {error}"
        ) from error
