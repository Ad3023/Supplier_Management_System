from rest_framework import generics
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated
from django.db.models import Prefetch
from rest_framework.response import Response

from .catalog_serializers import PublicCategorySerializer
from .buyer_api_serializers import (
    BuyerAPIProductSerializer,
    BuyerAPICartItemSerializer,
)
from .buyer_authentication import BuyerAPIKeyAuthentication
from .catalog_views import CatalogPagination
from .models import ProductColor
from .models import BuyerCart, BuyerCartItem, Category, Product
from .permissions import IsBuyerAPIKey
from .buyer_api_throttling import BuyerAPIThrottle


class BuyerAPIBaseView:
    authentication_classes = [BuyerAPIKeyAuthentication]
    permission_classes = [IsAuthenticated, IsBuyerAPIKey]
    throttle_classes = [BuyerAPIThrottle]
    throttle_scope = "buyer_api"


class BuyerAPIIdentityView(BuyerAPIBaseView, generics.GenericAPIView):
    def get(self, request):
        buyer = request.auth
        return Response({
            "buyer_id": buyer.pk,
            "company_name": buyer.company_name,
            "email": buyer.email,
            "status": buyer.status,
        })


class BuyerAPICategoryListView(BuyerAPIBaseView, generics.ListAPIView):
    serializer_class = PublicCategorySerializer

    def get_queryset(self):
        return Category.objects.filter(is_active=True).order_by("name")


class BuyerAPIProductListView(BuyerAPIBaseView, generics.ListAPIView):
    serializer_class = BuyerAPIProductSerializer
    pagination_class = CatalogPagination
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "sku", "description", "category__name"]
    ordering_fields = ["name", "wholesale_price"]
    ordering = ["name"]

    def get_queryset(self):
        queryset = Product.objects.select_related(
            "category", "inventory"
        ).prefetch_related(
            Prefetch("colors", queryset=ProductColor.objects.select_related("product"))
        ).filter(
            status=Product.Status.ACTIVE,
            is_published=True,
            category__is_active=True,
        )
        category_id = self.request.query_params.get("category")
        if category_id:
            if not category_id.isdigit():
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"category": "Enter a valid category ID."})
            queryset = queryset.filter(category_id=int(category_id))
        return queryset


class BuyerAPIProductDetailView(BuyerAPIBaseView, generics.RetrieveAPIView):
    serializer_class = BuyerAPIProductSerializer
    lookup_field = "pk"

    def get_queryset(self):
        return Product.objects.select_related(
            "category", "inventory"
        ).prefetch_related(
            Prefetch("colors", queryset=ProductColor.objects.select_related("product"))
        ).filter(
            status=Product.Status.ACTIVE,
            is_published=True,
            category__is_active=True,
        )
from decimal import Decimal

from django.db import transaction
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .buyer_account_serializers import (
    BuyerCartAddSerializer,
    BuyerCartQuantitySerializer,
    BuyerCartItemSerializer,
)
from .models import BuyerCart, BuyerCartItem, Product


def get_buyer_api_cart(request):
    cart, _ = BuyerCart.objects.get_or_create(buyer=request.auth)
    return cart


def serialize_buyer_api_cart(cart, request):
    items = list(
        cart.items.filter(
            product__status=Product.Status.ACTIVE,
            product__is_published=True,
            product__category__is_active=True,
        ).select_related("product__category", "product__inventory")
    )
    subtotal = sum(
        (item.product.effective_price * item.quantity for item in items),
        Decimal("0.00"),
    )
    return {
        "items": BuyerAPICartItemSerializer(
            items,
            many=True,
            context={"request": request},
        ).data,
        "subtotal": f"{subtotal:.2f}",
    }


class BuyerAPICartView(BuyerAPIBaseView, APIView):
    @transaction.atomic
    def get(self, request):
        cart = get_buyer_api_cart(request)
        cart.items.exclude(
            product__status=Product.Status.ACTIVE,
            product__is_published=True,
            product__category__is_active=True,
        ).delete()
        return Response(serialize_buyer_api_cart(cart, request))

    @transaction.atomic
    def post(self, request):
        serializer = BuyerCartAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        product = Product.objects.select_related("category").filter(
            pk=serializer.validated_data["product_id"],
            status=Product.Status.ACTIVE,
            is_published=True,
            category__is_active=True,
        ).first()

        if not product:
            raise ValidationError({
                "product_id": "This product is not available."
            })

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
            raise ValidationError({
                "quantity": (
                    f"The minimum order quantity is "
                    f"{product.minimum_order_quantity}."
                )
            })

        cart = BuyerCart.objects.select_for_update().get(
            pk=get_buyer_api_cart(request).pk
        )

        item = BuyerCartItem.objects.select_for_update().filter(
            cart=cart,
            product=product,
            color=color,
        ).first()

        total_quantity = quantity + (item.quantity if item else 0)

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

        return Response(
            serialize_buyer_api_cart(cart, request),
            status=status.HTTP_200_OK,
        )


class BuyerAPICartItemDetailView(BuyerAPIBaseView, APIView):
    @transaction.atomic
    def patch(self, request, item_id):
        serializer = BuyerCartQuantitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cart = get_buyer_api_cart(request)

        item = BuyerCartItem.objects.select_for_update().select_related(
            "product__category"
        ).filter(cart=cart, pk=item_id).first()

        if not item or not (
            item.product.status == Product.Status.ACTIVE
            and item.product.is_published
            and item.product.category.is_active
        ):
            raise ValidationError({
                "detail": "This cart item is no longer available."
            })

        quantity = serializer.validated_data["quantity"]

        if quantity < item.product.minimum_order_quantity:
            raise ValidationError({
                "quantity": (
                    f"The minimum order quantity is "
                    f"{item.product.minimum_order_quantity}."
                )
            })

        item.quantity = quantity
        item.save(update_fields=("quantity", "updated_at"))

        return Response(serialize_buyer_api_cart(cart, request))

    @transaction.atomic
    def delete(self, request, item_id):
        cart = get_buyer_api_cart(request)
        item = BuyerCartItem.objects.filter(
            cart=cart,
            pk=item_id,
        ).first()

        if not item:
            raise ValidationError({
                "detail": "This cart item does not exist."
            })

        item.delete()
        return Response(serialize_buyer_api_cart(cart, request))


