
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import BusinessBuyer, SupplierProfile

User = get_user_model()


class SupplierProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = SupplierProfile
        fields = (
            "id",
            "legal_name",
            "display_name",
            "registration_number",
            "tax_id",
            "email",
            "phone",
            "website",
            "address",
            "city",
            "country",
            "currency",
            "description",
            "updated_at",
        )
        read_only_fields = ("id", "updated_at")

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError(
                "Enter a three-letter currency code."
            )
        return value


class BuyerFieldsMixin:
    def validate_api_base_url(self, value):
        if not value:
            return value

        host = urlsplit(value).hostname
        is_local = host in {"localhost", "127.0.0.1"}

        if urlsplit(value).scheme != "https" and not (
            settings.DEBUG and is_local
        ):
            raise serializers.ValidationError(
                "Buyer integration URLs must use HTTPS."
            )

        return value


class BusinessBuyerRegistrationSerializer(serializers.ModelSerializer):
    phone = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=40,
    )
    city = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=100,
    )
    country = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=100,
    )

    class Meta:
        model = BusinessBuyer
        fields = (
            "company_name",
            "contact_name",
            "email",
            "phone",
            "city",
            "country",
            "address",
        )

    def validate_email(self, value):
        value = value.strip().lower()

        if BusinessBuyer.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "A buyer application with this email already exists."
            )

        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "This email is already used by another account."
            )

        return value


class BusinessBuyerSerializer(
    BuyerFieldsMixin,
    serializers.ModelSerializer,
):
    class Meta:
        model = BusinessBuyer
        fields = (
            "id",
            "company_name",
            "registration_number",
            "tax_id",
            "contact_name",
            "email",
            "phone",
            "website",
            "api_base_url",
            "address",
            "city",
            "country",
            "notes",
            "status",
            "rejection_reason",
            "api_key_prefix",
            "api_key_last_rotated_at",
            "reviewed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "status",
            "rejection_reason",
            "api_key_prefix",
            "api_key_last_rotated_at",
            "reviewed_at",
            "created_at",
            "updated_at",
        )

    def validate_email(self, value):
        value = value.strip().lower()

        if self.instance and (
            self.instance.user_id or self.instance.activation_token_hash
        ) and value.casefold() != self.instance.email.casefold():
            raise serializers.ValidationError(
                "The email cannot be changed while a buyer login "
                "is active or awaiting activation."
            )

        buyers = BusinessBuyer.objects.filter(email__iexact=value)

        if self.instance:
            buyers = buyers.exclude(pk=self.instance.pk)

        if buyers.exists():
            raise serializers.ValidationError(
                "A buyer application with this email already exists."
            )

        users = User.objects.filter(email__iexact=value)

        if self.instance and self.instance.user_id:
            users = users.exclude(pk=self.instance.user_id)

        if users.exists():
            raise serializers.ValidationError(
                "This email is already used by another account."
            )

        return value


class BuyerDecisionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=(
            BusinessBuyer.Status.APPROVED,
            BusinessBuyer.Status.REJECTED,
            BusinessBuyer.Status.SUSPENDED,
        )
    )

    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=False,
        max_length=1000,
        trim_whitespace=True,
    )

    def validate(self, attrs):
        decision = attrs["status"]
        reason = attrs.get("rejection_reason", "")

        if decision == BusinessBuyer.Status.REJECTED and not reason:
            raise serializers.ValidationError({
                "rejection_reason": (
                    "A reason is required when rejecting a buyer application."
                )
            })

        if decision != BusinessBuyer.Status.REJECTED and reason:
            raise serializers.ValidationError({
                "rejection_reason": (
                    "A rejection reason can only be provided when rejecting."
                )
            })

        return attrs


class BuyerRegistrationStartSerializer(BusinessBuyerRegistrationSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        trim_whitespace=False,
    )
    password_confirm = serializers.CharField(
        write_only=True,
        min_length=8,
        trim_whitespace=False,
    )

    class Meta(BusinessBuyerRegistrationSerializer.Meta):
        fields = BusinessBuyerRegistrationSerializer.Meta.fields + (
            "password",
            "password_confirm",
        )

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({
                "password_confirm": "The passwords do not match."
            })

        candidate = User(
            email=attrs["email"],
            first_name=attrs["contact_name"],
        )

        try:
            validate_password(attrs["password"], candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({
                "password": error.messages
            }) from error

        return attrs


class BuyerRegistrationVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.RegexField(
        regex=r"^\d{6}$",
        min_length=6,
        max_length=6,
    )

    def validate_email(self, value):
        return value.strip().lower()


class BuyerRegistrationResendSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()
