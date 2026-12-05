from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import ValidationError

from .models import (
    BuyerCart,
    BuyerCartItem,
    Inventory,
    Product,
    SupplierProfile,
    WholesaleOrder,
    WholesaleOrderItem,
    WholesalePayment,
)


def public_orderable_products():
    return Q(
        product__status=Product.Status.ACTIVE,
        product__is_published=True,
        product__category__is_active=True,
    )


@transaction.atomic
def place_order_from_cart(buyer):
    cart = (
        BuyerCart.objects.select_for_update()
        .filter(buyer=buyer)
        .first()
    )
    if not cart:
        raise ValidationError({"cart": "Your cart is empty."})

    cart.items.exclude(public_orderable_products()).delete()
    cart_items = list(
        BuyerCartItem.objects.select_for_update()
        .filter(cart=cart)
        .filter(public_orderable_products())
        .select_related("product__category")
        .order_by("product_id")
    )
    if not cart_items:
        raise ValidationError({"cart": "Your cart has no available products."})

    product_ids = [item.product_id for item in cart_items]
    products = list(
        Product.objects.select_for_update()
        .filter(
            pk__in=product_ids,
            status=Product.Status.ACTIVE,
            is_published=True,
            category__is_active=True,
        )
        .select_related("category")
        .order_by("pk")
    )
    if len(products) != len(product_ids):
        raise ValidationError(
            {"cart": "One or more products are no longer available. Review your cart."}
        )
    products_by_id = {product.pk: product for product in products}

    inventories = list(
        Inventory.objects.select_for_update()
        .filter(product_id__in=product_ids)
        .order_by("product_id")
    )
    inventory_by_product = {inventory.product_id: inventory for inventory in inventories}
    subtotal = Decimal("0.00")
    for item in cart_items:
        product = products_by_id[item.product_id]
        if item.quantity < product.minimum_order_quantity:
            raise ValidationError(
                {
                    "cart": (
                        f"{product.name} requires a minimum order of "
                        f"{product.minimum_order_quantity}."
                    )
                }
            )
        inventory = inventory_by_product.get(product.pk)
        if not inventory:
            raise ValidationError({"cart": f"{product.name} is out of stock."})
        available_stock = inventory.physical_stock - inventory.reserved_stock
        if item.quantity > available_stock:
            raise ValidationError(
                {
                    "cart": (
                        f"Only {available_stock} units of {product.name} are currently "
                        "available."
                    )
                }
            )
        subtotal += product.wholesale_price * item.quantity

    currency = (
        SupplierProfile.objects.order_by("pk")
        .values_list("currency", flat=True)
        .first()
        or "ETB"
    )
    order = WholesaleOrder.objects.create(
        buyer=buyer,
        buyer_company_name=buyer.company_name,
        status=WholesaleOrder.Status.AWAITING_PAYMENT,
        payment_status=WholesaleOrder.PaymentStatus.PENDING,
        currency=currency,
        subtotal=subtotal,
        total=subtotal,
    )
    for item in cart_items:
        product = products_by_id[item.product_id]
        line_total = product.wholesale_price * item.quantity
        WholesaleOrderItem.objects.create(
            order=order,
            product=product,
            product_name=product.name,
            sku=product.sku,
            category_name=product.category.name,
            quantity=item.quantity,
            unit_price=product.wholesale_price,
            line_total=line_total,
        )
        inventory = inventory_by_product[product.pk]
        inventory.reserved_stock += item.quantity
        inventory.save(update_fields=["reserved_stock", "updated_at"])
    BuyerCartItem.objects.filter(pk__in=[item.pk for item in cart_items]).delete()
    return order


@transaction.atomic
def cancel_unpaid_order(order_number, *, buyer=None):
    orders = WholesaleOrder.objects.select_for_update().filter(order_number=order_number)
    if buyer is not None:
        orders = orders.filter(buyer=buyer)
    order = orders.first()
    if not order:
        raise ValidationError({"detail": "This order does not exist."})
    if (
        order.status != WholesaleOrder.Status.AWAITING_PAYMENT
        or order.payment_status != WholesaleOrder.PaymentStatus.PENDING
    ):
        raise ValidationError(
            {"status": "Only unpaid orders awaiting payment can be cancelled."}
        )
    if order.payments.filter(status=WholesalePayment.Status.PENDING).exists():
        raise ValidationError(
            {"payment": "Cancel the active payment session before cancelling this order."}
        )

    items = list(
        WholesaleOrderItem.objects.select_for_update()
        .filter(order=order, product__isnull=False)
        .order_by("product_id")
    )
    product_ids = [item.product_id for item in items]
    inventories = list(
        Inventory.objects.select_for_update()
        .filter(product_id__in=product_ids)
        .order_by("product_id")
    )
    inventory_by_product = {inventory.product_id: inventory for inventory in inventories}
    for item in items:
        inventory = inventory_by_product.get(item.product_id)
        if inventory is None or inventory.reserved_stock < item.quantity:
            raise ValidationError(
                {
                    "inventory": (
                        "The order reservation is inconsistent. Contact the supplier "
                        "before retrying."
                    )
                }
            )
        inventory.reserved_stock -= item.quantity
        inventory.save(update_fields=["reserved_stock", "updated_at"])

    order.status = WholesaleOrder.Status.CANCELLED
    order.payment_status = WholesaleOrder.PaymentStatus.CANCELLED
    order.save(update_fields=["status", "payment_status", "updated_at"])
    return order


@transaction.atomic
def ship_order_inventory(order):
    items = list(
        WholesaleOrderItem.objects.select_for_update()
        .filter(order=order)
        .order_by("product_id")
    )
    required_by_product = {}
    for item in items:
        if item.product_id is None:
            raise ValidationError(
                {"inventory": "A product is missing from this order. Contact support."}
            )
        required_by_product[item.product_id] = (
            required_by_product.get(item.product_id, 0) + item.quantity
        )

    inventories = list(
        Inventory.objects.select_for_update()
        .filter(product_id__in=required_by_product)
        .order_by("product_id")
    )
    inventory_by_product = {inventory.product_id: inventory for inventory in inventories}
    for product_id, quantity in required_by_product.items():
        inventory = inventory_by_product.get(product_id)
        if (
            inventory is None
            or inventory.physical_stock < quantity
            or inventory.reserved_stock < quantity
        ):
            raise ValidationError(
                {"inventory": "The order reservation is inconsistent. Contact support."}
            )
        inventory.physical_stock -= quantity
        inventory.reserved_stock -= quantity
        inventory.save(update_fields=["physical_stock", "reserved_stock", "updated_at"])
