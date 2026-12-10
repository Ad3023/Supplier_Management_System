
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone

from .models import SupplierEmailVerification

VERIFICATION_LIFETIME = timedelta(minutes=10)
RESEND_COOLDOWN = timedelta(minutes=1)
MAX_VERIFICATION_ATTEMPTS = 5
VERIFICATION_LOCKOUT = timedelta(minutes=15)


class EmailDeliveryError(Exception):
    pass


def is_email_verified(user):
    return SupplierEmailVerification.objects.filter(
        user=user,
        verified_at__isnull=False,
        verified_email__iexact=user.email,
    ).exists()


def send_resend_email(user, code):
    message = (
        f"Hello {user.first_name or user.username},\n\n"
        f"Your email verification code is: {code}\n\n"
        "Enter this code in Supplier Management within 10 minutes. "
        "Do not share this code with anyone."
    )

    try:
        sent = send_mail(
            subject="Your Supplier Management verification code",
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        if sent != 1:
            raise EmailDeliveryError(
                "The supplier verification email was not sent."
            )
    except Exception as error:
        if isinstance(error, EmailDeliveryError):
            raise
        raise EmailDeliveryError(
            f"Could not send supplier verification email: {error}"
        ) from error


def send_verification_code(user, *, bypass_cooldown=False):
    with transaction.atomic():
        SupplierEmailVerification.objects.get_or_create(user=user)
        verification = SupplierEmailVerification.objects.select_for_update().get(user=user)
        now = timezone.now()

        if (
            verification.verified_at
            and verification.verified_email.casefold() == user.email.casefold()
        ):
            return False

        if verification.locked_until and now < verification.locked_until:
            return False

        if (
            not bypass_cooldown
            and verification.last_sent_at
            and now - verification.last_sent_at < RESEND_COOLDOWN
        ):
            return False

        code = f"{secrets.randbelow(1_000_000):06d}"

        verification.verified_email = ""
        verification.token_hash = make_password(code)
        verification.expires_at = now + VERIFICATION_LIFETIME
        verification.last_sent_at = now
        verification.attempt_count = 0
        verification.locked_until = None

        verification.save(
            update_fields=(
                "verified_email",
                "token_hash",
                "expires_at",
                "last_sent_at",
                "attempt_count",
                "locked_until",
                "updated_at",
            )
        )

        send_resend_email(user, code)

    return True


def verify_email_code(user_id, code):
    try:
        verification = SupplierEmailVerification.objects.select_for_update().get(
            user_id=user_id
        )
    except SupplierEmailVerification.DoesNotExist:
        return False

    if (
        verification.verified_at
        and verification.verified_email.casefold()
        == verification.user.email.casefold()
    ):
        return True

    now = timezone.now()

    if verification.locked_until and now < verification.locked_until:
        return False

    if (
        not verification.expires_at
        or verification.expires_at <= now
        or not verification.token_hash
    ):
        verification.token_hash = ""
        verification.expires_at = None
        verification.save(
            update_fields=("token_hash", "expires_at", "updated_at")
        )
        return False

    if not check_password(code, verification.token_hash):
        verification.attempt_count += 1

        if verification.attempt_count >= MAX_VERIFICATION_ATTEMPTS:
            verification.locked_until = now + VERIFICATION_LOCKOUT

        verification.save(
            update_fields=("attempt_count", "locked_until", "updated_at")
        )
        return False

    verification.verified_email = verification.user.email.strip().lower()
    verification.verified_at = timezone.now()
    verification.token_hash = ""
    verification.expires_at = None
    verification.attempt_count = 0
    verification.locked_until = None

    verification.save(
        update_fields=(
            "verified_email",
            "verified_at",
            "token_hash",
            "expires_at",
            "attempt_count",
            "locked_until",
            "updated_at",
        )
    )

    return True
