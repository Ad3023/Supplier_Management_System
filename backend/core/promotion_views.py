from django.db.models import Q
from django.utils import timezone
from rest_framework import generics
from rest_framework.permissions import AllowAny

from .catalog_views import CatalogPagination
from .models import Product, Promotion
from .permissions import IsSupplierAdmin
from .promotion_serializers import PromotionSerializer, PublicPromotionSerializer


class PublicPromotionListView(generics.ListAPIView):
    serializer_class = PublicPromotionSerializer
    permission_classes = [AllowAny]
    pagination_class = CatalogPagination

    def get_queryset(self):
        now = timezone.now()
        return (
            Promotion.objects.select_related(
                "product",
                "product__category",
                "product__inventory",
            )
            .filter(
                is_active=True,
            )
            .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
            .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
            .filter(
                Q(product__isnull=True)
                | Q(
                    product__status=Product.Status.ACTIVE,
                    product__is_published=True,
                    product__category__is_active=True,
                )
            )
            .order_by("-created_at", "id")
        )


class PromotionListCreateView(generics.ListCreateAPIView):
    serializer_class = PromotionSerializer
    permission_classes = [IsSupplierAdmin]
    pagination_class = CatalogPagination
    queryset = Promotion.objects.select_related("product", "product__category")

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class PromotionDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PromotionSerializer
    permission_classes = [IsSupplierAdmin]
    queryset = Promotion.objects.select_related("product", "product__category")

    def perform_update(self, serializer):
        promotion = serializer.instance
        old_image_name = promotion.banner_image.name if promotion.banner_image else ""
        image_storage = promotion.banner_image.storage
        promotion = serializer.save()
        if old_image_name and old_image_name != promotion.banner_image.name:
            image_storage.delete(old_image_name)

    def perform_destroy(self, instance):
        image = instance.banner_image
        instance.delete()
        if image:
            image.delete(save=False)
