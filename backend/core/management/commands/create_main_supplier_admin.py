import re
import smtplib
import sys
from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

from core.email_verification import EmailDeliveryError, is_email_verified, send_verification_code
from core.models import SupplierEmailVerification
from core.roles import (
    MAIN_SUPPLIER_ADMIN_ROLE,
    SUPPLIER_ADMIN_ROLE,
    SUPPLIER_ROLE_NAMES,
)

User = get_user_model()


class Command(BaseCommand):
    help = "Create or safely configure the single Main Supplier Admin account."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="Email address for the Main Supplier Admin.")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        try:
            validate_email(email)
        except ValidationError as error:
            raise CommandError("Enter a valid email address.") from error

        user = User.objects.filter(email__iexact=email).first()
        if user and (not user.is_active or user.is_superuser):
            raise CommandError(
                "The existing account is inactive or a Django superuser; review it manually."
            )

        other_main_admins = User.objects.filter(
            groups__name=MAIN_SUPPLIER_ADMIN_ROLE
        ).distinct()
        if user:
            other_main_admins = other_main_admins.exclude(pk=user.pk)
        if other_main_admins.exists():
            raise CommandError(
                "A Main Supplier Admin already exists. No account or role was changed."
            )

        if user and not user.groups.filter(name=MAIN_SUPPLIER_ADMIN_ROLE).exists():
            if not sys.stdin.isatty():
                raise CommandError(
                    "An account already uses this email. Run interactively to confirm "
                    "assigning it the Main Supplier Admin role."
                )
            confirmation = input(
                f"Assign the Main Supplier Admin role to existing account {email}? Type 'yes' to continue: "
            )
            if confirmation.strip().lower() != "yes":
                raise CommandError("No account or role was changed.")

        if user is None:
            if not sys.stdin.isatty():
                raise CommandError(
                    "Run this command from an interactive terminal to enter the password securely."
                )
            username = self._unique_username(email)
            candidate = User(username=username, email=email)
            password = getpass("Set Main Supplier Admin password: ")
            confirmation = getpass("Confirm Main Supplier Admin password: ")
            if not password or password != confirmation:
                raise CommandError("The password was empty or the two entries did not match.")
            try:
                validate_password(password, candidate)
            except ValidationError as error:
                raise CommandError("Password rejected: " + " ".join(error.messages)) from error

        try:
            with transaction.atomic():
                if user is None:
                    user = User.objects.create_user(
                        username=username,
                        email=email,
                        password=password,
                    )

                main_group, _ = Group.objects.get_or_create(name=MAIN_SUPPLIER_ADMIN_ROLE)
                managed_groups = Group.objects.filter(name__in=SUPPLIER_ROLE_NAMES)
                user.groups.remove(*managed_groups)
                user.groups.add(main_group)

                verification = SupplierEmailVerification.objects.filter(user=user).first()
                pending_code = bool(
                    verification
                    and verification.token_hash
                    and verification.expires_at
                    and verification.expires_at > timezone.now()
                )
                verification_sent = False
                if not is_email_verified(user) and not pending_code:
                    verification_sent = send_verification_code(
                        user,
                        bypass_cooldown=True,
                    )
                    if not verification_sent:
                        raise CommandError(
                            "A verification code cannot currently be sent. "
                            "Wait for any active lockout to expire and retry."
                        )
        except IntegrityError as error:
            raise CommandError(
                "An account for this email was created concurrently. "
                "No duplicate account was created; run the command again."
            ) from error
        except (EmailDeliveryError, OSError, smtplib.SMTPException) as error:
            raise CommandError(
                "The account was not changed because the verification email could not be sent."
            ) from error

        if verification_sent:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Main Supplier Admin configured for {email}. "
                    "Verify the email before signing in."
                )
            )
        elif is_email_verified(user):
            self.stdout.write(
                self.style.SUCCESS(
                    f"Main Supplier Admin is already configured for {email}."
                )
            )
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Main Supplier Admin configured for {email}. "
                    "A verification code is already pending; check the email inbox."
                )
            )

    @staticmethod
    def _unique_username(email):
        username_field = User._meta.get_field(User.USERNAME_FIELD)
        max_length = username_field.max_length or 150
        base = re.sub(r"[^\w.@+-]", "-", email.partition("@")[0]).strip(".") or "supplier-admin"
        base = base[:max_length]
        username = base
        suffix = 1
        while User.objects.filter(**{f"{User.USERNAME_FIELD}__iexact": username}).exists():
            suffix_text = f"-{suffix}"
            username = f"{base[:max_length - len(suffix_text)]}{suffix_text}"
            suffix += 1
        return username
