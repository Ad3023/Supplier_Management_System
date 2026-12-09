
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import Group
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .email_verification import EmailDeliveryError
from .models import BusinessBuyer, BuyerRegistrationVerification
from .roles import BUSINESS_BUYER_ROLE


User = get_user_model()

OTP_LIFETIME = timedelta(minutes=10)
OTP_RESEND_COOLDOWN = timedelta(minutes=1)
MAX_OTP_ATTEMPTS = 5
OTP_LOCKOUT_DURATION = timedelta(minutes=15)


class BuyerRegistrationError(Exception):
    pass


def _send_buyer_registration_otp(email, code):
    subject = "Verify your business buyer email"

    message = (
        "Hello,\n\n"
        "Thank you for registering as a business buyer.\n\n"
        f"Your email verification code is: {code}\n\n"
        "This code expires in 10 minutes. "
        "Do not share this code with anyone.\n\n"
        "If you did not request this registration, "
        "you can ignore this email.\n\n"
        "Supplier Management System"
    )

    try:
        sent = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
    except Exception as error:
        raise EmailDeliveryError(
            "Could not send the buyer verification email."
        ) from error

    if sent != 1:
        raise EmailDeliveryError(
            "The buyer verification email was not accepted for delivery."
        )


def _generate_otp():
    return f"{secrets.randbelow(1_000_000):06d}"


def _check_email_availability(email):
    if BusinessBuyer.objects.filter(email__iexact=email).exists():
        raise BuyerRegistrationError(
            "A buyer application with this email already exists."
        )

    if User.objects.filter(email__iexact=email).exists():
        raise BuyerRegistrationError(
            "This email is already used by another account."
        )


@transaction.atomic
def start_buyer_registration(details, password):
    email = details["email"].strip().lower()

    _check_email_availability(email)

    now = timezone.now()

    registration = (
        BuyerRegistrationVerification.objects
        .select_for_update()
        .filter(email__iexact=email)
        .first()
    )

    if registration:
        if registration.locked_until and now < registration.locked_until:
            raise BuyerRegistrationError(
                "Too many verification attempts. Please try again later."
            )

        if (
            registration.last_sent_at
            and now - registration.last_sent_at < OTP_RESEND_COOLDOWN
        ):
            raise BuyerRegistrationError(
                "A verification code was recently sent. Please wait before trying again."
            )
    else:
        registration = BuyerRegistrationVerification(email=email)

    registration.company_name = details["company_name"].strip()
    registration.contact_name = details["contact_name"].strip()
    registration.phone = details["phone"].strip()
    registration.city = details["city"].strip()
    registration.country = details["country"].strip()
    registration.address = details.get("address", "").strip()

    registration.password_hash = make_password(password)

    code = _generate_otp()

    registration.otp_hash = make_password(code)
    registration.expires_at = now + OTP_LIFETIME
    registration.last_sent_at = now
    registration.attempt_count = 0
    registration.locked_until = None

    registration.save()

    _send_buyer_registration_otp(email, code)

    return registration


@transaction.atomic
def resend_buyer_registration_otp(email):
    email = email.strip().lower()
    now = timezone.now()

    registration = (
        BuyerRegistrationVerification.objects
        .select_for_update()
        .filter(email__iexact=email)
        .first()
    )

    if not registration:
        raise BuyerRegistrationError(
            "No pending email verification was found for this address."
        )

    if registration.locked_until and now < registration.locked_until:
        raise BuyerRegistrationError(
            "Verification is temporarily locked. Please try again later."
        )

    if (
        registration.last_sent_at
        and now - registration.last_sent_at < OTP_RESEND_COOLDOWN
    ):
        raise BuyerRegistrationError(
            "Please wait one minute before requesting another code."
        )

    code = _generate_otp()

    registration.otp_hash = make_password(code)
    registration.expires_at = now + OTP_LIFETIME
    registration.last_sent_at = now
    registration.attempt_count = 0
    registration.locked_until = None

    registration.save(
        update_fields=[
            "otp_hash",
            "expires_at",
            "last_sent_at",
            "attempt_count",
            "locked_until",
            "updated_at",
        ]
    )

    _send_buyer_registration_otp(email, code)

    return registration


@transaction.atomic
def verify_buyer_registration(email, code):
    email = email.strip().lower()
    now = timezone.now()
    error_message = None
    buyer = None

    registration = (
        BuyerRegistrationVerification.objects
        .select_for_update()
        .filter(email__iexact=email)
        .first()
    )

    if not registration:
        error_message = "No pending email verification was found."

    elif registration.locked_until and now < registration.locked_until:
        error_message = (
            "Verification is temporarily locked. Please try again later."
        )

    elif (
        not registration.otp_hash
        or not registration.expires_at
        or registration.expires_at <= now
    ):
        registration.otp_hash = ""
        registration.expires_at = None
        registration.save(
            update_fields=["otp_hash", "expires_at", "updated_at"]
        )
        error_message = "The verification code has expired. Request a new code."

    elif not check_password(code, registration.otp_hash):
        registration.attempt_count += 1

        if registration.attempt_count >= MAX_OTP_ATTEMPTS:
            registration.locked_until = now + OTP_LOCKOUT_DURATION

        registration.save(
            update_fields=[
                "attempt_count",
                "locked_until",
                "updated_at",
            ]
        )

        error_message = "The verification code is incorrect."

    else:
        _check_email_availability(email)

        user = User(
            username=f"buyer-{secrets.token_hex(8)}",
            email=email,
            first_name=registration.contact_name,
            password=registration.password_hash,
        )
        user.save()

        buyer = BusinessBuyer.objects.create(
            company_name=registration.company_name,
            contact_name=registration.contact_name,
            email=email,
            phone=registration.phone,
            city=registration.city,
            country=registration.country,
            address=registration.address,
            status=BusinessBuyer.Status.PENDING,
            user=user,
        )

        buyer_group, _ = Group.objects.get_or_create(
            name=BUSINESS_BUYER_ROLE
        )
        user.groups.add(buyer_group)

        registration.delete()

    if error_message:
        raise BuyerRegistrationError(error_message)

    return buyer
