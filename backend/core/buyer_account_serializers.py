from rest_framework import serializers

from .catalog_serializers import ProductColorSerializer, PublicProductSerializer
from .models import BuyerCartItem


class BuyerAccountActivationSerializer(serializers.Serializer):
    buyer_id = serializers.IntegerField(min_value=1)
    token = serializers.CharField(trim_whitespace=False)
    password = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)


class BuyerLoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        return value.strip().lower()


class BuyerCartAddSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)
    color_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class BuyerCartQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)


class BuyerCartItemSerializer(serializers.ModelSerializer):
    product = PublicProductSerializer(read_only=True)
    color = ProductColorSerializer(read_only=True)
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = BuyerCartItem
        fields = ("id", "product", "color", "quantity", "line_total")
        read_only_fields = fields

    def get_line_total(self, item):
        return f"{item.product.effective_price * item.quantity:.2f}"
