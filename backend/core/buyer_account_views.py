import secrets
from decimal import Decimal

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.hashers import check_password
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .buyer_credentials import issue_buyer_api_key
from .buyer_account_serializers import (
    BuyerAccountActivationSerializer,
    BuyerCartAddSerializer,
    BuyerCartItemSerializer,
    BuyerCartQuantitySerializer,
    BuyerLoginSerializer,
)
from .buyer_accounts import (
    create_buyer_activation_token,
    send_buyer_activation_email,
)
from .email_verification import EmailDeliveryError
from .models import ProductColor
from .models import (
    BusinessBuyer,
    BuyerCart,
    BuyerCartItem,
    Product,
)
from .permissions import IsBusinessBuyer
from .roles import BUSINESS_BUYER_ROLE

User = get_user_model()
@method_decorator(csrf_protect, name="dispatch")
class BuyerAccountActivationView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        serializer = BuyerAccountActivationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        buyer = (
            BusinessBuyer.objects.select_for_update()
            .filter(pk=serializer.validated_data["buyer_id"])
            .first()
        )
        token = serializer.validated_data["token"]
        if (
            not buyer
            or buyer.status != BusinessBuyer.Status.APPROVED
            or buyer.user_id
            or not buyer.activation_token_hash
            or not buyer.activation_token_expires_at
            or buyer.activation_token_expires_at <= timezone.now()
            or not check_password(token, buyer.activation_token_hash)
        ):
            raise ValidationError({"detail": "This activation link is invalid or expired."})

        if User.objects.filter(email__iexact=buyer.email).exists():
            raise ValidationError(
                {"email": "This business email is already used by another account."}
            )

        candidate = User(
            username=f"buyer-{buyer.pk}",
            email=buyer.email,
            first_name=buyer.contact_name[:150],
        )
        try:
            validate_password(serializer.validated_data["password"], candidate)
        except DjangoValidationError as error:
            raise ValidationError({"password": error.messages}) from error

        username = candidate.username
        while User.objects.filter(username__iexact=username).exists():
            username = f"buyer-{buyer.pk}-{secrets.token_hex(4)}"
        user = User.objects.create_user(
            username=username,
            email=buyer.email.strip().lower(),
            first_name=buyer.contact_name[:150],
            password=serializer.validated_data["password"],
        )
        group, _ = Group.objects.get_or_create(name=BUSINESS_BUYER_ROLE)
        user.groups.add(group)
        buyer.user = user
        buyer.activation_token_hash = ""
        buyer.activation_token_expires_at = None
        buyer.save(
            update_fields=(
                "user",
                "activation_token_hash",
                "activation_token_expires_at",
                "updated_at",
            )
        )
        return Response(
            {
                "buyer": {
                    "id": buyer.pk,
                    "company_name": buyer.company_name,
                    "email": buyer.email,
                }
            },
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_protect, name="dispatch")
class BuyerLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = BuyerLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = (
            User.objects.filter(
                email__iexact=serializer.validated_data["email"],
                groups__name=BUSINESS_BUYER_ROLE,
            )
            .distinct()
            .first()
        )
        user = (
            authenticate(
                request=request,
                username=account.get_username(),
                password=serializer.validated_data["password"],
            )
            if account
            else None
        )
        buyer = (
            BusinessBuyer.objects.filter(
                user=user,
                status=BusinessBuyer.Status.APPROVED,
            ).first()
            if user
            else None
        )
        if not user or not buyer:
            raise AuthenticationFailed("Invalid email or password.")
        login(request, user)
        return Response(
            {
                "buyer": {
                    "id": buyer.pk,
                    "company_name": buyer.company_name,
                    "email": buyer.email,
                }
            }
        )


class BuyerCurrentUserView(APIView):
    permission_classes = [IsBusinessBuyer]

    def get(self, request):
        buyer = request.user.business_buyer_account
        return Response(
            {
                "buyer": {
                    "id": buyer.pk,
                    "company_name": buyer.company_name,
                    "email": buyer.email,
                }
            }
        )


@method_decorator(csrf_protect, name="dispatch")
class BuyerGenerateAPIKeyView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessBuyer]

    @transaction.atomic
    def post(self, request):
        buyer = BusinessBuyer.objects.select_for_update().get(
            pk=request.user.business_buyer_account.pk
        )

        if buyer.status != BusinessBuyer.Status.APPROVED:
            return Response(
                {"detail": "Only approved buyers can generate API keys."},
                status=status.HTTP_403_FORBIDDEN,
            )

        api_key = issue_buyer_api_key(buyer)

        buyer.save(
            update_fields=[
                "api_key_prefix",
                "api_key_hash",
                "api_key_last_rotated_at",
            ]
        )

        return Response(
            {
                "api_key": api_key,
                "detail": (
                    "API key generated successfully. "
                    "Copy and store it securely; it will not be shown again."
                ),
                "api_key_last_rotated_at": buyer.api_key_last_rotated_at,
            },
            status=status.HTTP_200_OK,
        )


@method_decorator(csrf_protect, name="dispatch")
class BuyerRevokeAPIKeyView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessBuyer]

    @transaction.atomic
    def post(self, request):
        buyer = BusinessBuyer.objects.select_for_update().get(
            pk=request.user.business_buyer_account.pk
        )

        if buyer.status != BusinessBuyer.Status.APPROVED:
            return Response(
                {"detail": "Only approved buyers can revoke API keys."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not buyer.api_key_prefix and not buyer.api_key_hash:
            return Response(
                {"detail": "No active API key exists."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        buyer.api_key_prefix = None
        buyer.api_key_hash = ""

        buyer.save(
            update_fields=[
                "api_key_prefix",
                "api_key_hash",
                "updated_at",
            ]
        )

        return Response(
            {"detail": "API key revoked successfully."},
            status=status.HTTP_200_OK,
        )


@method_decorator(csrf_protect, name="dispatch")
class BuyerLogoutView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessBuyer]

    def post(self, request):
        logout(request)
        return Response({"detail": "Logged out."})


def public_cart_items(cart):
    return cart.items.filter(
        product__status=Product.Status.ACTIVE,
        product__is_published=True,
        product__category__is_active=True,
    ).select_related("product__category")


def remove_unavailable_cart_items(cart):
    cart.items.exclude(
        product__status=Product.Status.ACTIVE,
        product__is_published=True,
        product__category__is_active=True,
    ).delete()


def serialize_cart(cart, request):
    items = list(public_cart_items(cart))
    subtotal = sum(
        (item.product.effective_price * item.quantity for item in items),
        Decimal("0.00"),
    )
    return {
        "items": BuyerCartItemSerializer(
            items,
            many=True,
            context={"request": request},
        ).data,
        "subtotal": f"{subtotal:.2f}",
    }


def get_buyer_cart(request):
    cart, _ = BuyerCart.objects.get_or_create(
        buyer=request.user.business_buyer_account,
    )
    return cart


class BuyerCartView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessBuyer]

    @transaction.atomic
    def get(self, request):
        cart = get_buyer_cart(request)
        remove_unavailable_cart_items(cart)
        return Response(serialize_cart(cart, request))

    @transaction.atomic
    def post(self, request):
        serializer = BuyerCartAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = (
            Product.objects.select_related("category")
            .filter(
                pk=serializer.validated_data["product_id"],
                status=Product.Status.ACTIVE,
                is_published=True,
                category__is_active=True,
            )
            .first()
        )
        if not product:
            raise ValidationError({"product_id": "This product is not available."})
        color_id = serializer.validated_data.get("color_id")
        color = None

        if color_id is not None:
            color = ProductColor.objects.filter(
                pk=color_id,
                product=product,
            ).first()
            if not color:
                raise ValidationError({
                    "color_id": "Choose a valid color for this product."
                })
        elif product.colors.exists():
            raise ValidationError({
                "color_id": "Please choose a product color."
            })

        quantity = serializer.validated_data["quantity"]
        if quantity < product.minimum_order_quantity:
            raise ValidationError(
                {"quantity": f"The minimum order quantity is {product.minimum_order_quantity}."}
            )

        cart = get_buyer_cart(request)
        cart = BuyerCart.objects.select_for_update().get(pk=cart.pk)
        item = (
            BuyerCartItem.objects.select_for_update()
            .filter(cart=cart, product=product, color=color)
            .first()
        )
        total_quantity = quantity + (item.quantity if item else 0)
        if total_quantity < product.minimum_order_quantity:
            raise ValidationError(
                {"quantity": f"The minimum order quantity is {product.minimum_order_quantity}."}
            )
        if item:
            item.quantity = total_quantity
            item.save(update_fields=("quantity", "updated_at"))
        else:
            BuyerCartItem.objects.create(
                cart=cart,
                product=product,
                color=color,
                quantity=total_quantity,
            )
        return Response(serialize_cart(cart, request), status=status.HTTP_200_OK)


class BuyerCartItemDetailView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessBuyer]

    @transaction.atomic
    def patch(self, request, item_id):
        serializer = BuyerCartQuantitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart = get_buyer_cart(request)
        item = (
            BuyerCartItem.objects.select_for_update()
            .select_related("product__category")
            .filter(cart=cart, pk=item_id)
            .first()
        )
        if not item or not (
            item.product.status == Product.Status.ACTIVE
            and item.product.is_published
            and item.product.category.is_active
        ):
            raise ValidationError({"detail": "This cart item is no longer available."})
        quantity = serializer.validated_data["quantity"]
        if quantity < item.product.minimum_order_quantity:
            raise ValidationError(
                {
                    "quantity": (
                        f"The minimum order quantity is "
                        f"{item.product.minimum_order_quantity}."
                    )
                }
            )
        item.quantity = quantity
        item.save(update_fields=("quantity", "updated_at"))
        return Response(serialize_cart(cart, request))

    @transaction.atomic
    def delete(self, request, item_id):
        cart = get_buyer_cart(request)
        item = BuyerCartItem.objects.filter(cart=cart, pk=item_id).first()
        if not item:
            raise ValidationError({"detail": "This cart item does not exist."})
        item.delete()
        return Response(serialize_cart(cart, request))

