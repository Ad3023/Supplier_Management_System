
from rest_framework import serializers

from .models import (
    WholesaleOrder,
    WholesaleOrderItem,
    WholesaleOrderStatusHistory,
)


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


class BuyerAPIOrderItemInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    buyer_product_id = serializers.CharField(
        max_length=64, required=False, allow_blank=True
    )
    variant_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )
    color_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )
    quantity = serializers.IntegerField(min_value=1)

    def to_internal_value(self, data):
        unknown_fields = set(data) - set(self.fields)
        if unknown_fields:
            raise serializers.ValidationError({
                field: "Unknown order item field."
                for field in sorted(unknown_fields)
            })
        return super().to_internal_value(data)

    def validate(self, attrs):
        if "variant_id" in attrs and "color_id" in attrs:
            raise serializers.ValidationError(
                "Use variant_id instead of color_id; do not provide both."
            )
        if "variant_id" in attrs:
            attrs["color_id"] = attrs.pop("variant_id")
        return attrs


class BuyerAPIOrderCreateSerializer(serializers.Serializer):
    buyer_reference = serializers.UUIDField()
    items = BuyerAPIOrderItemInputSerializer(many=True, allow_empty=False)

    def to_internal_value(self, data):
        unknown_fields = set(data) - set(self.fields)
        if unknown_fields:
            raise serializers.ValidationError({
                field: "Unknown order field."
                for field in sorted(unknown_fields)
            })
        return super().to_internal_value(data)

    def validate_items(self, items):
        seen = set()
        for item in items:
            key = (item["product_id"], item.get("color_id"))
            if key in seen:
                raise serializers.ValidationError(
                    "The same product and color cannot appear more than once."
                )
            seen.add(key)
        return items


class WholesaleOrderItemSerializer(serializers.ModelSerializer):
    supplier_product_id = serializers.IntegerField(
        source="product_id",
        read_only=True,
        allow_null=True,
    )
    variant_id = serializers.IntegerField(
        source="color_id",
        read_only=True,
        allow_null=True,
    )
    product_image = serializers.SerializerMethodField()

    class Meta:
        model = WholesaleOrderItem
        fields = (
            "supplier_product_id",
            "product_name",
            "sku",
            "product_image",
            "category_name",
            "color_name",
            "color",
            "variant_id",
            "variant_sku",
            "quantity",
            "shipped_quantity",
            "delivered_quantity",
            "unit_price",
            "line_total",
        )
        read_only_fields = fields

    def get_product_image(self, item):
        product = item.product

        if not product or not product.image:
            return None

        image_name = product.image.name

        if not image_name:
            return None

        if image_name.startswith(("http://", "https://")):
            return image_name

        from .catalog_serializers import ProductImageStorage

        image_url = ProductImageStorage().url(image_name)

        request = self.context.get("request")

        if request:
            return request.build_absolute_uri(image_url)

        return image_url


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


API_ORDER_STATUS = {
    WholesaleOrder.Status.AWAITING_PAYMENT: "pending",
    WholesaleOrder.Status.CONFIRMED: "approved",
    WholesaleOrder.Status.PROCESSING: "processing",
    WholesaleOrder.Status.SHIPPED: "shipped",
    WholesaleOrder.Status.DELIVERED: "delivered",
    WholesaleOrder.Status.REJECTED: "rejected",
    WholesaleOrder.Status.CANCELLED: "cancelled",
}


class BuyerAPIWholesaleOrderSerializer(BuyerWholesaleOrderSerializer):
    status = serializers.SerializerMethodField()

    class Meta(BuyerWholesaleOrderSerializer.Meta):
        fields = BuyerWholesaleOrderSerializer.Meta.fields
        read_only_fields = fields

    def get_status(self, order):
        return API_ORDER_STATUS[order.status]


class BuyerAPIOrderStatusHistorySerializer(serializers.ModelSerializer):
    from_status = serializers.SerializerMethodField()
    to_status = serializers.SerializerMethodField()

    class Meta:
        model = WholesaleOrderStatusHistory
        fields = ("from_status", "to_status", "created_at")
        read_only_fields = fields

    def get_from_status(self, history):
        return (
            API_ORDER_STATUS.get(history.from_status)
            if history.from_status
            else None
        )

    def get_to_status(self, history):
        return API_ORDER_STATUS[history.to_status]


class SupplierWholesaleOrderSerializer(BuyerWholesaleOrderSerializer):
    buyer_email = serializers.EmailField(source="buyer.email", read_only=True)

    class Meta(BuyerWholesaleOrderSerializer.Meta):
        fields = (
            "buyer_email",
            *BuyerWholesaleOrderSerializer.Meta.fields,
        )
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
                {
                    field: "Unknown order field."
                    for field in sorted(unknown_fields)
                }
            )
        return super().to_internal_value(data)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                {
                    "non_field_errors": (
                        "Provide a fulfillment status or tracking detail."
                    )
                }
            )
        return attrs
