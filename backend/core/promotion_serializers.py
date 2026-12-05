from rest_framework import serializers

from .catalog_serializers import PublicProductSerializer
from .models import Product, Promotion

MAX_PROMOTION_IMAGE_SIZE = 5 * 1024 * 1024


class PromotionImageField(serializers.ImageField):
    def to_internal_value(self, data):
        if getattr(data, "size", 0) > MAX_PROMOTION_IMAGE_SIZE:
            raise serializers.ValidationError(
                "Promotion images must be 5 MB or smaller."
            )
        return super().to_internal_value(data)


class PublicPromotionSerializer(serializers.ModelSerializer):
    product = PublicProductSerializer(read_only=True)

    class Meta:
        model = Promotion
        fields = (
            "id",
            "title",
            "description",
            "offer_text",
            "banner_image",
            "starts_at",
            "ends_at",
            "product",
        )
        read_only_fields = fields


class PromotionSerializer(serializers.ModelSerializer):
    banner_image = PromotionImageField(required=False, allow_null=True)

    class Meta:
        model = Promotion
        fields = (
            "id",
            "title",
            "description",
            "offer_text",
            "product",
            "banner_image",
            "starts_at",
            "ends_at",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        starts_at = attrs.get(
            "starts_at",
            self.instance.starts_at if self.instance else None,
        )
        ends_at = attrs.get(
            "ends_at",
            self.instance.ends_at if self.instance else None,
        )
        if starts_at and ends_at and ends_at <= starts_at:
            raise serializers.ValidationError(
                {"ends_at": "The end time must be later than the start time."}
            )

        product = attrs.get(
            "product",
            self.instance.product if self.instance else None,
        )
        if product and not (
            product.status == Product.Status.ACTIVE
            and product.is_published
            and product.category.is_active
        ):
            raise serializers.ValidationError(
                {"product": "Choose an active, published product."}
            )
        return attrs
