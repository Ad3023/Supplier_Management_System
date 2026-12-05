from rest_framework import serializers

from .models import Inventory, Product


class InventoryProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    physical_stock = serializers.SerializerMethodField()
    reserved_stock = serializers.SerializerMethodField()
    available_stock = serializers.SerializerMethodField()
    minimum_stock_level = serializers.SerializerMethodField()
    stock_status = serializers.SerializerMethodField()
    inventory_updated_at = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "sku",
            "category_name",
            "physical_stock",
            "reserved_stock",
            "available_stock",
            "minimum_stock_level",
            "stock_status",
            "inventory_updated_at",
        )

    @staticmethod
    def get_inventory(product):
        return getattr(product, "inventory", None)

    def get_physical_stock(self, product):
        inventory = self.get_inventory(product)
        return inventory.physical_stock if inventory else 0

    def get_reserved_stock(self, product):
        inventory = self.get_inventory(product)
        return inventory.reserved_stock if inventory else 0

    def get_available_stock(self, product):
        return self.get_physical_stock(product) - self.get_reserved_stock(product)

    def get_minimum_stock_level(self, product):
        inventory = self.get_inventory(product)
        return inventory.minimum_stock_level if inventory else 0

    def get_stock_status(self, product):
        available = self.get_available_stock(product)
        if available <= 0:
            return "out_of_stock"
        if available <= self.get_minimum_stock_level(product):
            return "low_stock"
        return "in_stock"

    def get_inventory_updated_at(self, product):
        inventory = self.get_inventory(product)
        return inventory.updated_at if inventory else product.updated_at


class InventoryUpdateSerializer(serializers.Serializer):
    physical_stock = serializers.IntegerField(required=False, min_value=0)
    minimum_stock_level = serializers.IntegerField(required=False, min_value=0)

    def to_internal_value(self, data):
        unknown_fields = set(data) - set(self.fields)
        if unknown_fields:
            raise serializers.ValidationError(
                {field: "Unknown inventory field." for field in sorted(unknown_fields)}
            )
        return super().to_internal_value(data)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Provide physical_stock or minimum_stock_level."
            )
        inventory = getattr(self.context["product"], "inventory", None)
        reserved_stock = inventory.reserved_stock if inventory else 0
        if attrs.get("physical_stock", reserved_stock) < reserved_stock:
            raise serializers.ValidationError(
                {"physical_stock": "Physical stock cannot be less than reserved stock."}
            )
        return attrs

    def update(self, instance, validated_data):
        inventory, _ = Inventory.objects.get_or_create(product=instance)
        for field, value in validated_data.items():
            setattr(inventory, field, value)
        inventory.save(update_fields=[*validated_data, "updated_at"])
        return inventory
