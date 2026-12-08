import json
import os
import secrets
import urllib.error
import urllib.request
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.hashers import make_password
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
    api_key = os.getenv("RESEND_API_KEY", "").strip()

    if not api_key:
        raise EmailDeliveryError("RESEND_API_KEY is not configured.")

    query = urlencode({"buyer_id": buyer.pk, "token": token})
    activation_url = (
        f"{settings.FRONTEND_BASE_URL}/buyer/activate?{query}"
    )

    email_text = (
        f"Hello {buyer.contact_name},\n\n"
        f"Your business account for {buyer.company_name} has been approved. "
        "Use the link below to set your password and sign in:\n\n"
        f"{activation_url}\n\n"
        "This link expires in 24 hours. If you did not request a buyer account, "
        "contact the supplier.\n"
    )

    payload = {
        "from": os.getenv(
            "RESEND_FROM_EMAIL",
            "Supplier Management <onboarding@resend.dev>",
        ),
        "to": [buyer.email],
        "subject": "Activate your wholesale buyer account",
        "text": email_text,
    }

    request = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "SupplierManagementSystem/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))

            if response.status not in (200, 201) or not result.get("id"):
                raise EmailDeliveryError(
                    "Resend did not confirm the buyer activation email."
                )

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise EmailDeliveryError(
            f"Resend API error ({error.code}): {details}"
        ) from error

    except urllib.error.URLError as error:
        raise EmailDeliveryError(
            f"Could not connect to Resend: {error.reason}"
        ) from error
