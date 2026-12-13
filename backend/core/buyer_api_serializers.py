from rest_framework import serializers

from .catalog_serializers import (
    ProductColorImageField,
    ProductColorSerializer,
    PublicProductImageField,
    PublicProductSerializer,
)
from .models import Inventory, ProductColor


class BuyerAPIProductSerializer(PublicProductSerializer):
    supplier_product_id = serializers.IntegerField(source="pk", read_only=True)
    category_id = serializers.IntegerField(read_only=True)
    wholesale_price = serializers.SerializerMethodField()
    available_stock = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    variants = serializers.SerializerMethodField()

    class Meta(PublicProductSerializer.Meta):
        fields = (
            *PublicProductSerializer.Meta.fields,
            "sku",
            "supplier_product_id",
            "category_id",
            "available_stock",
            "images",
            "variants",
        )

    def get_wholesale_price(self, product):
        return f"{product.effective_price:.2f}"

    def get_available_stock(self, product):
        try:
            product_stock = product.inventory.available_stock
        except Inventory.DoesNotExist:
            product_stock = 0
        return product_stock + sum(
            color.available_stock
            for color in product.colors.all()
            if color.physical_stock is not None
        )

    def get_images(self, product):
        image_field = PublicProductImageField()
        image_field.bind("image", self)
        images = []
        if product.image:
            image = image_field.to_representation(product.image)
            if image:
                images.append(image)
        for color in product.colors.all():
            color_image_field = ProductColorImageField()
            color_image_field.bind("image", self)
            image = color_image_field.to_representation(color.image)
            if image:
                images.append(image)
        return images

    def get_variants(self, product):
        colors = product.colors.all()
        return BuyerAPIProductVariantSerializer(
            colors,
            many=True,
            context=self.context,
        ).data


class BuyerAPIProductVariantSerializer(serializers.ModelSerializer):
    supplier_variant_id = serializers.IntegerField(source="pk", read_only=True)
    sku = serializers.SerializerMethodField()
    color = serializers.CharField(source="name", read_only=True)
    price = serializers.SerializerMethodField()
    available_stock = serializers.IntegerField(read_only=True)
    image = ProductColorImageField(read_only=True)

    class Meta:
        model = ProductColor
        fields = (
            "supplier_variant_id",
            "sku",
            "color",
            "size",
            "price",
            "available_stock",
            "image",
        )
        read_only_fields = fields

    def get_sku(self, color):
        return color.sku or f"{color.product.sku}-{color.pk}"

    def get_price(self, color):
        return f"{color.effective_price:.2f}"
from .models import BuyerCartItem


class BuyerAPICartItemSerializer(serializers.ModelSerializer):
    product = BuyerAPIProductSerializer(read_only=True)
    color = ProductColorSerializer(read_only=True)
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = BuyerCartItem
        fields = ("id", "product", "color", "quantity", "line_total")
        read_only_fields = fields

    def get_line_total(self, item):
        return f"{item.product.effective_price * item.quantity:.2f}"
