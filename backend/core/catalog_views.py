from django.db import transaction
from django.db.models import Count
from django.db.models.deletion import ProtectedError
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, AllowAny

from .catalog_serializers import (
    CategorySerializer,
    ProductColorSerializer,
    ProductSerializer,
    PublicCategorySerializer,
    PublicProductSerializer,
    SupplierProductColorSerializer,
)
from .models import Category, Product, ProductColor
from .permissions import IsSupplierAdmin, IsSupplierMember


class CatalogPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


def parse_bool_filter(value, field_name):
    if value is None or value == "":
        return None
    if value.lower() in {"true", "1"}:
        return True
    if value.lower() in {"false", "0"}:
        return False
    raise ValidationError({field_name: "Choose true or false."})


class PublicCategoryListView(generics.ListAPIView):
    serializer_class = PublicCategorySerializer
    permission_classes = [AllowAny]
    pagination_class = None
    queryset = Category.objects.filter(is_active=True)
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "description"]
    ordering_fields = ["name"]
    ordering = ["name"]


class PublicProductListView(generics.ListAPIView):
    serializer_class = PublicProductSerializer
    permission_classes = [AllowAny]
    pagination_class = CatalogPagination
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "description", "category__name"]
    ordering_fields = ["name", "wholesale_price"]
    ordering = ["name"]

    def get_queryset(self):
        queryset = Product.objects.select_related("category", "inventory").filter(
            status=Product.Status.ACTIVE,
            is_published=True,
            category__is_active=True,
        )
        category_id = self.request.query_params.get("category")
        if category_id:
            try:
                queryset = queryset.filter(category_id=int(category_id))
            except ValueError:
                raise ValidationError({"category": "Enter a valid category ID."})
        return queryset


class PublicProductDetailView(generics.RetrieveAPIView):
    serializer_class = PublicProductSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return Product.objects.select_related("category", "inventory").filter(
            status=Product.Status.ACTIVE,
            is_published=True,
            category__is_active=True,
        )


class CategoryListCreateView(generics.ListCreateAPIView):
    serializer_class = CategorySerializer
    permission_classes = [IsSupplierMember]
    pagination_class = CatalogPagination
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def get_queryset(self):
        queryset = Category.objects.annotate(catalog_product_count=Count("products"))
        active = parse_bool_filter(self.request.query_params.get("is_active"), "is_active")
        return queryset.filter(is_active=active) if active is not None else queryset

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class CategoryDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CategorySerializer
    permission_classes = [IsSupplierMember]
    queryset = Category.objects.annotate(catalog_product_count=Count("products"))

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise ValidationError(
                {"detail": "A category cannot be deleted while products use it."}
            )


class ProductColorListCreateView(generics.ListCreateAPIView):
    serializer_class = SupplierProductColorSerializer
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    permission_classes = [IsSupplierAdmin]

    def get_product(self):
        return generics.get_object_or_404(Product, pk=self.kwargs["product_pk"])

    def get_queryset(self):
        return ProductColor.objects.filter(product_id=self.kwargs["product_pk"])

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["product"] = self.get_product()
        return context

    def perform_create(self, serializer):
        serializer.save(product=self.get_product())


class ProductColorDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SupplierProductColorSerializer
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    permission_classes = [IsSupplierAdmin]

    def get_queryset(self):
        return ProductColor.objects.filter(product_id=self.kwargs["product_pk"])

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["product"] = generics.get_object_or_404(
            Product, pk=self.kwargs["product_pk"]
        )
        return context

    def perform_update(self, serializer):
        color = serializer.instance
        old_image_name = color.image.name if color.image else ""
        image_storage = color.image.storage
        updated_color = serializer.save()
        if old_image_name and old_image_name != updated_color.image.name:
            image_storage.delete(old_image_name)

    def perform_destroy(self, instance):
        image = instance.image
        instance.delete()
        if image:
            image.delete(save=False)


class ProductListCreateView(generics.ListCreateAPIView):
    serializer_class = ProductSerializer
    pagination_class = CatalogPagination
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "sku", "description", "category__name"]
    ordering_fields = ["name", "sku", "wholesale_price", "created_at"]
    ordering = ["name"]

    def get_permissions(self):
        permission_class = (
            IsSupplierMember if self.request.method in SAFE_METHODS else IsSupplierAdmin
        )
        return [permission_class()]

    def get_queryset(self):
        queryset = Product.objects.select_related("category", "inventory")
        category_id = self.request.query_params.get("category")
        if category_id:
            try:
                queryset = queryset.filter(category_id=int(category_id))
            except ValueError:
                raise ValidationError({"category": "Enter a valid category ID."})
        product_status = self.request.query_params.get("status")
        if product_status:
            if product_status not in Product.Status.values:
                raise ValidationError({"status": "Choose active or inactive."})
            queryset = queryset.filter(status=product_status)
        return queryset

    def perform_create(self, serializer):
        serializer.save()


class ProductDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ProductSerializer
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def get_permissions(self):
        permission_class = (
            IsSupplierMember if self.request.method in SAFE_METHODS else IsSupplierAdmin
        )
        return [permission_class()]

    def get_queryset(self):
        return Product.objects.select_related("category", "inventory")

    def perform_update(self, serializer):
        product = serializer.instance
        old_image_name = product.image.name if product.image else ""
        image_storage = product.image.storage
        product = serializer.save()
        if old_image_name and old_image_name != product.image.name:
            image_storage.delete(old_image_name)

    @transaction.atomic
    def perform_destroy(self, instance):
        instance = Product.objects.select_for_update().get(pk=instance.pk)
        active_orders = instance.wholesale_order_items.filter(
            order__status__in=(
                "awaiting_payment",
                "confirmed",
                "processing",
                "shipped",
            )
        )
        if active_orders.exists():
            raise ValidationError(
                {"detail": "A product cannot be deleted while active orders contain it."}
            )
        image = instance.image
        instance.delete()
        if image:
            image.delete(save=False)
