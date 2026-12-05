from hashlib import sha256

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.utils import timezone
from rest_framework import serializers

from .email_verification import is_email_verified, send_verification_code
from .models import SupplierInvitation
from .roles import (
    MAIN_SUPPLIER_ADMIN_ROLE,
    SUPPLIER_ADMIN_ROLE,
    SUPPLIER_ROLE_CHOICES,
    SUPPLIER_ROLE_NAMES,
    SUPPLIER_STAFF_ROLE,
)

User = get_user_model()


class UserAccountSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "is_active",
            "role",
        )
        read_only_fields = fields

    def get_role(self, user):
        if user.is_superuser:
            return SUPPLIER_ADMIN_ROLE
        group_names = {group.name for group in user.groups.all()}
        if MAIN_SUPPLIER_ADMIN_ROLE in group_names:
            return MAIN_SUPPLIER_ADMIN_ROLE
        return next((name for name in SUPPLIER_ROLE_NAMES if name in group_names), None)


class SupplierInvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate(self, attrs):
        if "role" in self.initial_data:
            raise serializers.ValidationError(
                {"role": "Supplier invitations can only grant supplier staff access."}
            )
        return attrs

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "An account already uses this email. Ask the user to sign in instead."
            )
        return value


class SupplierInvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    username = serializers.CharField(min_length=3, max_length=150)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is already registered.")
        return value

    def validate(self, attrs):
        if "role" in self.initial_data:
            raise serializers.ValidationError(
                {"role": "Supplier invitations can only grant supplier staff access."}
            )
        token_digest = sha256(attrs["token"].encode("utf-8")).hexdigest()
        invitation = SupplierInvitation.objects.filter(
            token_hash=token_digest,
            accepted_at__isnull=True,
            expires_at__gt=timezone.now(),
        ).first()
        if invitation is None or User.objects.filter(email__iexact=invitation.email).exists():
            raise serializers.ValidationError(
                {"token": "This supplier invitation is invalid or expired."}
            )

        candidate = User(
            username=attrs["username"],
            email=invitation.email,
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            validate_password(attrs["password"], candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages}) from error
        attrs["token_digest"] = token_digest
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        try:
            invitation = SupplierInvitation.objects.select_for_update().get(
                token_hash=validated_data["token_digest"],
                accepted_at__isnull=True,
                expires_at__gt=timezone.now(),
            )
        except SupplierInvitation.DoesNotExist as error:
            raise serializers.ValidationError(
                {"token": "This supplier invitation is invalid or expired."}
            ) from error

        if User.objects.filter(email__iexact=invitation.email).exists():
            raise serializers.ValidationError(
                {"token": "This supplier invitation is invalid or expired."}
            )

        user = User.objects.create_user(
            username=validated_data["username"],
            email=invitation.email,
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            password=validated_data["password"],
        )
        staff_group, _ = Group.objects.get_or_create(name=SUPPLIER_STAFF_ROLE)
        user.groups.add(staff_group)
        invitation.accepted_at = timezone.now()
        invitation.token_hash = None
        invitation.save(update_fields=("accepted_at", "token_hash", "updated_at"))
        send_verification_code(user, bypass_cooldown=True)
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        return value.strip().lower()


class EmailVerificationRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class EmailVerificationConfirmSerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.RegexField(regex=r"^\d{6}$", min_length=6, max_length=6)

    def validate_email(self, value):
        return value.strip().lower()


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        try:
            user_id = force_str(urlsafe_base64_decode(attrs["uid"]))
            user = User.objects.get(pk=user_id, is_active=True)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            raise serializers.ValidationError({"detail": "This reset link is invalid or expired."})

        if not default_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError({"detail": "This reset link is invalid or expired."})

        if not is_email_verified(user):
            raise serializers.ValidationError({"detail": "This reset link is invalid or expired."})

        validate_password(attrs["new_password"], user)
        attrs["user"] = user
        return attrs


class SupplierRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=SUPPLIER_ROLE_CHOICES)
