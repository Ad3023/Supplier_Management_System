from rest_framework import serializers

from .models import WholesaleOrder, WholesaleOrderItem


class BuyerWholesaleOrderCreateSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if data:
            raise serializers.ValidationError(
                {
                    "non_field_errors": (
                        "Orders are created from your cart; order values are calculated by the server."
                    )
                }
            )
        return {}


class WholesaleOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = WholesaleOrderItem
        fields = (
            "product_name",
            "sku",
            "category_name",
            "quantity",
            "unit_price",
            "line_total",
        )
        read_only_fields = fields


class BuyerWholesaleOrderSerializer(serializers.ModelSerializer):
    items = WholesaleOrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = WholesaleOrder
        fields = (
            "order_number",
            "buyer_company_name",
            "status",
            "payment_status",
            "currency",
            "subtotal",
            "total",
            "tracking_carrier",
            "tracking_number",
            "created_at",
            "updated_at",
            "items",
        )
        read_only_fields = fields


class SupplierWholesaleOrderSerializer(BuyerWholesaleOrderSerializer):
    buyer_email = serializers.EmailField(source="buyer.email", read_only=True)

    class Meta(BuyerWholesaleOrderSerializer.Meta):
        fields = ("buyer_email", *BuyerWholesaleOrderSerializer.Meta.fields)
        read_only_fields = fields


class SupplierWholesaleOrderUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=(
            WholesaleOrder.Status.PROCESSING,
            WholesaleOrder.Status.SHIPPED,
            WholesaleOrder.Status.DELIVERED,
            WholesaleOrder.Status.CANCELLED,
        ),
        required=False,
    )
    tracking_carrier = serializers.CharField(max_length=100, required=False)
    tracking_number = serializers.CharField(max_length=120, required=False)

    def to_internal_value(self, data):
        unknown_fields = set(data) - set(self.fields)
        if unknown_fields:
            raise serializers.ValidationError(
                {field: "Unknown order field." for field in sorted(unknown_fields)}
            )
        return super().to_internal_value(data)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                {"non_field_errors": "Provide a fulfillment status or tracking detail."}
            )
        return attrs
