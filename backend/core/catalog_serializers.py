from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from .models import Category, Inventory, Product, ProductColor
from .storage import ProductImageStorage

MAX_PRODUCT_IMAGE_SIZE = 5 * 1024 * 1024


class PublicProductImageField(serializers.ImageField):
    def to_representation(self, value):
        if not value or not value.name:
            return None

        image_name = value.name
        if image_name.startswith(("http://", "https://")):
            return image_name

        image_url = ProductImageStorage().url(image_name)
        request = self.context.get("request")
        return request.build_absolute_uri(image_url) if request else image_url


class ProductImageField(serializers.ImageField):
    def to_internal_value(self, data):
        if getattr(data, "size", 0) > MAX_PRODUCT_IMAGE_SIZE:
            raise serializers.ValidationError("Product images must be 5 MB or smaller.")
        return super().to_internal_value(data)


class ProductColorImageField(PublicProductImageField):
    def to_internal_value(self, data):
        if getattr(data, "size", 0) > MAX_PRODUCT_IMAGE_SIZE:
            raise serializers.ValidationError("Color images must be 5 MB or smaller.")
        return super(PublicProductImageField, self).to_internal_value(data)


class ProductColorSerializer(serializers.ModelSerializer):
    image = ProductColorImageField()

    class Meta:
        model = ProductColor
        fields = ("id", "name", "image")
        read_only_fields = ("id",)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Color name cannot be blank.")

        colors = ProductColor.objects.filter(
            product=self.context["product"],
            name__iexact=value,
        )
        if self.instance:
            colors = colors.exclude(pk=self.instance.pk)
        if colors.exists():
            raise serializers.ValidationError(
                "This color already exists for this product."
            )
        return value


class SupplierProductColorSerializer(ProductColorSerializer):
    wholesale_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        allow_null=True,
    )
    physical_stock = serializers.IntegerField(
        min_value=0,
        required=False,
        allow_null=True,
    )
    reserved_stock = serializers.IntegerField(read_only=True)
    available_stock = serializers.IntegerField(read_only=True)

    class Meta(ProductColorSerializer.Meta):
        fields = (
            "id",
            "name",
            "sku",
            "size",
            "wholesale_price",
            "physical_stock",
            "reserved_stock",
            "available_stock",
            "image",
        )

    def validate(self, attrs):
        physical_stock = attrs.get("physical_stock", self.instance.physical_stock if self.instance else None)
        reserved_stock = self.instance.reserved_stock if self.instance else None
        if physical_stock is None and reserved_stock:
            raise serializers.ValidationError({
                "physical_stock": "Cannot disable variant stock while units are reserved."
            })
        if physical_stock is not None and reserved_stock is None:
            attrs["reserved_stock"] = 0
        elif physical_stock is not None and reserved_stock is not None and reserved_stock > physical_stock:
            raise serializers.ValidationError({
                "physical_stock": "Stock cannot be lower than the number of reserved units."
            })
        return attrs


class CategorySerializer(serializers.ModelSerializer):
    product_count = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = (
            "id",
            "name",
            "description",
            "is_active",
            "product_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "product_count", "created_at", "updated_at")

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Category name cannot be blank.")
        categories = Category.objects.filter(name__iexact=value)
        if self.instance:
            categories = categories.exclude(pk=self.instance.pk)
        if categories.exists():
            raise serializers.ValidationError("A category with this name already exists.")
        return value

    def get_product_count(self, category):
        if hasattr(category, "catalog_product_count"):
            return category.catalog_product_count
        return category.products.count()


class PublicCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "description")
        read_only_fields = fields


class PublicProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    is_available = serializers.SerializerMethodField()
    image = PublicProductImageField(read_only=True)
    colors = ProductColorSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "name_am",
            "brand",
            "tags",
            "discount_price",
            "category",
            "category_name",
            "description",
            "wholesale_price",
            "minimum_order_quantity",
            "is_available",
            "image",
            "colors",
        )
        read_only_fields = fields

    def get_is_available(self, product):
        try:
            inventory = product.inventory
        except Inventory.DoesNotExist:
            return False
        return inventory.available_stock > 0


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    image = ProductImageField(required=False, allow_null=True)
    wholesale_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    initial_stock = serializers.IntegerField(
        min_value=0,
        required=False,
        write_only=True,
    )
    physical_stock = serializers.SerializerMethodField()
    reserved_stock = serializers.SerializerMethodField()
    available_stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "name_am",
            "brand",
            "tags",
            "discount_price",
            "sku",
            "category",
            "category_name",
            "description",
            "wholesale_price",
            "minimum_order_quantity",
            "image",
            "status",
            "is_published",
            "physical_stock",
            "reserved_stock",
            "available_stock",
            "initial_stock",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "physical_stock",
            "reserved_stock",
            "available_stock",
            "created_at",
            "updated_at",
        )
        extra_kwargs = {
            "minimum_order_quantity": {"min_value": 1},
        }

    def validate_sku(self, value):
        value = value.strip().upper()
        products = Product.objects.filter(sku__iexact=value)
        if self.instance:
            products = products.exclude(pk=self.instance.pk)
        if products.exists():
            raise serializers.ValidationError("A product with this SKU already exists.")
        return value

    def validate_category(self, value):
        if (
            not value.is_active
            and (not self.instance or value.pk != self.instance.category_id)
        ):
            raise serializers.ValidationError("Choose an active category.")
        return value

    def validate(self, attrs):
        wholesale_price = attrs.get(
            "wholesale_price",
            getattr(self.instance, "wholesale_price", None),
        )
        discount_price = attrs.get(
            "discount_price",
            getattr(self.instance, "discount_price", None),
        )
        if discount_price is not None and wholesale_price is not None:
            if discount_price <= 0 or discount_price >= wholesale_price:
                raise serializers.ValidationError({
                    "discount_price": "Discount price must be greater than zero and lower than the regular price."
                })

        if self.instance and "initial_stock" in attrs:
            raise serializers.ValidationError(
                {"initial_stock": "Initial stock can only be set when creating a product."}
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        initial_stock = validated_data.pop("initial_stock", 0)
        product = Product.objects.create(
            **validated_data,
            created_by=self.context["request"].user,
        )
        Inventory.objects.create(product=product, physical_stock=initial_stock)
        return product

    def get_physical_stock(self, product):
        inventory = getattr(product, "inventory", None)
        return inventory.physical_stock if inventory else 0

    def get_reserved_stock(self, product):
        inventory = getattr(product, "inventory", None)
        return inventory.reserved_stock if inventory else 0

    def get_available_stock(self, product):
        inventory = getattr(product, "inventory", None)
        return inventory.available_stock if inventory else 0
