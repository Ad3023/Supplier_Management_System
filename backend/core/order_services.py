import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import ValidationError

from .models import (
    BuyerWebhookEvent,
    BuyerCart,
    BuyerCartItem,
    BusinessBuyer,
    Inventory,
    Product,
    ProductColor,
    SupplierProfile,
    WholesaleOrder,
    WholesaleOrderItem,
    WholesalePayment,
    WholesaleOrderStatusHistory,
)


def notify_supplier_admins_of_purchase_order(order):
    from django.contrib.auth import get_user_model

    from .models import AdminNotification
    from .roles import MAIN_SUPPLIER_ADMIN_ROLE, SUPPLIER_ADMIN_ROLE

    User = get_user_model()
    recipients = User.objects.filter(
        Q(is_superuser=True)
        | Q(groups__name__in=[
            MAIN_SUPPLIER_ADMIN_ROLE,
            SUPPLIER_ADMIN_ROLE,
        ]),
        is_active=True,
    ).distinct()

    AdminNotification.objects.bulk_create([
        AdminNotification(
            recipient=recipient,
            buyer=order.buyer,
            title="New purchase order",
            message=(
                f"{order.buyer_company_name} placed "
                f"order {order.order_number}."
            ),
            link="/purchase-orders",
        )
        for recipient in recipients
    ])


def schedule_purchase_order_notification(order):
    transaction.on_commit(
        lambda: notify_supplier_admins_of_purchase_order(order),
        robust=True,
    )


def public_orderable_products():
    return Q(
        product__status=Product.Status.ACTIVE,
        product__is_published=True,
        product__category__is_active=True,
    )


def order_variant_sku(product, color):
    if color is None:
        return ""
    return color.sku or f"{product.sku}-{color.pk}"


def order_item_price(product, color):
    return color.effective_price if color else product.effective_price


def color_tracks_stock(color):
    return color is not None and color.physical_stock is not None


def available_order_stock(inventory, color):
    if color_tracks_stock(color):
        return color.physical_stock - (color.reserved_stock or 0)
    if inventory is None:
        return 0
    return inventory.physical_stock - inventory.reserved_stock


def record_order_status_change(order, new_status, changed_by=None):
    if order.status == new_status:
        return
    WholesaleOrderStatusHistory.objects.create(
        order=order,
        from_status=order.status,
        to_status=new_status,
        changed_by=changed_by,
    )


def queue_buyer_order_event(order, event_type, *, occurred_at=None):
    from django.utils import timezone

    occurred_at = occurred_at or timezone.now()
    event_id = uuid.uuid4()
    event_payload = {
        "event_id": str(event_id),
        "event_type": event_type,
        "supplier_order_id": str(order.order_number),
        "buyer_id": order.buyer_id,
        "timestamp": occurred_at.isoformat(),
        "delivery_timestamp": (
            occurred_at.isoformat()
            if event_type == BuyerWebhookEvent.EventType.DELIVERED
            else None
        ),
        "items": [
            {
                "product_id": item.product_id,
                "variant_id": item.color_id,
                "sku": item.sku,
                "ordered_quantity": item.quantity,
                "shipped_quantity": item.shipped_quantity,
                "delivered_quantity": item.delivered_quantity,
            }
            for item in order.items.all()
        ],
    }
    return BuyerWebhookEvent.objects.create(
        event_id=event_id,
        buyer=order.buyer,
        order=order,
        event_type=event_type,
        target_url=order.buyer.webhook_url,
        signing_nonce=order.buyer.webhook_secret_nonce,
        payload=event_payload,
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
        BuyerCartItem.objects.select_for_update(of=("self",))
        .filter(cart=cart)
        .filter(public_orderable_products())
        .select_related("product__category", "color")
        .order_by("product_id", "color_id")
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
    color_ids = sorted({item.color_id for item in cart_items if item.color_id})
    colors = list(
        ProductColor.objects.select_for_update()
        .filter(pk__in=color_ids)
        .order_by("pk")
    )
    colors_by_id = {color.pk: color for color in colors}
    subtotal = Decimal("0.00")
    required_by_product = {}
    reserved_by_product = {}
    for item in cart_items:
        product = products_by_id[item.product_id]
        color = colors_by_id.get(item.color_id)
        if item.quantity < product.minimum_order_quantity:
            raise ValidationError(
                {
                    "cart": (
                        f"{product.name} requires a minimum order of "
                        f"{product.minimum_order_quantity}."
                    )
                }
            )
        if item.color_id and (
            color is None or color.product_id != product.pk
        ):
            raise ValidationError({"cart": "A selected variant is unavailable."})
        inventory = inventory_by_product.get(product.pk)
        available_stock = available_order_stock(inventory, color)
        if item.quantity > available_stock:
            raise ValidationError(
                {
                    "cart": (
                        f"Only {available_stock} units of {product.name} are currently "
                        "available."
                    )
                }
            )
        if not color_tracks_stock(color):
            required_by_product[product.pk] = (
                required_by_product.get(product.pk, 0) + item.quantity
            )
        subtotal += order_item_price(product, color) * item.quantity

    for product_id, quantity in required_by_product.items():
        inventory = inventory_by_product.get(product_id)
        product = products_by_id[product_id]
        available_stock = available_order_stock(inventory, None)
        if quantity > available_stock:
            raise ValidationError(
                {
                    "cart": (
                        f"Only {available_stock} units of {product.name} are currently "
                        "available."
                    )
                }
            )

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
        color = colors_by_id.get(item.color_id)
        unit_price = order_item_price(product, color)
        line_total = unit_price * item.quantity
        WholesaleOrderItem.objects.create(
            order=order,
            product=product,
            color=color,
            color_name=color.name if color else "",
            variant_sku=order_variant_sku(product, color),
            product_name=product.name,
            sku=product.sku,
            category_name=product.category.name,
            quantity=item.quantity,
            unit_price=unit_price,
            line_total=line_total,
        )
        if color_tracks_stock(color):
            color.reserved_stock = (color.reserved_stock or 0) + item.quantity
            color.save(update_fields=["reserved_stock", "updated_at"])
        else:
            reserved_by_product[product.pk] = (
                reserved_by_product.get(product.pk, 0) + item.quantity
            )
    for product_id, quantity in reserved_by_product.items():
        inventory = inventory_by_product[product_id]
        inventory.reserved_stock += quantity
        inventory.save(update_fields=["reserved_stock", "updated_at"])
    BuyerCartItem.objects.filter(pk__in=[item.pk for item in cart_items]).delete()
    schedule_purchase_order_notification(order)
    return order


@transaction.atomic
def place_order_from_api(buyer, buyer_reference, items):
    # Lock the buyer to serialize simultaneous requests using the same reference.
    locked_buyer = BusinessBuyer.objects.select_for_update().get(pk=buyer.pk)

    if locked_buyer.status != BusinessBuyer.Status.APPROVED:
        raise ValidationError({"buyer": "This buyer is not approved."})

    existing_order = (
        WholesaleOrder.objects.filter(
            buyer=locked_buyer,
            buyer_reference=buyer_reference,
        )
        .prefetch_related("items")
        .first()
    )

    requested_items = sorted(
        [
            (
                item["product_id"],
                item.get("color_id"),
                item["quantity"],
                item.get("buyer_product_id", ""),
            )
            for item in items
        ],
        key=lambda row: (row[0], row[1] or 0, row[2], row[3]),
    )

    if existing_order:
        existing_items = sorted(
            [
                (
                    item.product_id,
                    item.color_id,
                    item.quantity,
                    item.buyer_product_id,
                )
                for item in existing_order.items.all()
            ],
            key=lambda row: (row[0], row[1] or 0, row[2], row[3]),
        )
        if requested_items != existing_items:
            raise ValidationError({
                "buyer_reference": (
                    "This reference was already used for a different order."
                )
            })
        return existing_order, False

    product_ids = sorted({item["product_id"] for item in items})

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
    products_by_id = {product.pk: product for product in products}

    if len(products_by_id) != len(product_ids):
        raise ValidationError({
            "items": "One or more products do not exist or are not available."
        })

    inventories = list(
        Inventory.objects.select_for_update()
        .filter(product_id__in=product_ids)
        .order_by("product_id")
    )
    inventory_by_product = {
        inventory.product_id: inventory for inventory in inventories
    }

    color_ids = sorted({
        item["color_id"]
        for item in items
        if item.get("color_id") is not None
    })
    colors = list(
        ProductColor.objects.select_for_update()
        .filter(
            pk__in=color_ids,
            product_id__in=product_ids,
        )
        .order_by("pk")
    )
    colors_by_id = {color.pk: color for color in colors}

    if len(colors_by_id) != len(color_ids):
        raise ValidationError({
            "items": "One or more selected colors do not belong to their products."
        })

    required_by_product = {}
    required_by_color = {}
    subtotal = Decimal("0.00")

    for item in items:
        product = products_by_id[item["product_id"]]
        quantity = item["quantity"]
        color_id = item.get("color_id")
        color = colors_by_id.get(color_id)

        if quantity < product.minimum_order_quantity:
            raise ValidationError({
                "items": (
                    f"{product.name} requires a minimum order of "
                    f"{product.minimum_order_quantity}."
                )
            })

        if product.colors.exists() and color is None:
            raise ValidationError({
                "items": f"Please choose a color for {product.name}."
            })

        inventory = inventory_by_product.get(product.pk)
        if color_tracks_stock(color):
            if quantity > available_order_stock(inventory, color):
                raise ValidationError({
                    "items": (
                        f"Only {available_order_stock(inventory, color)} units of "
                        f"{product.name} ({color.name}) are currently available."
                    )
                })
            required_by_color[color.pk] = (
                required_by_color.get(color.pk, 0) + quantity
            )
        else:
            if inventory is None:
                raise ValidationError({
                    "items": f"{product.name} is out of stock."
                })
            required_by_product[product.pk] = (
                required_by_product.get(product.pk, 0) + quantity
            )
        subtotal += order_item_price(product, color) * quantity

    for product_id, quantity in required_by_product.items():
        inventory = inventory_by_product[product_id]
        available_stock = available_order_stock(inventory, None)
        product = products_by_id[product_id]

        if quantity > available_stock:
            raise ValidationError({
                "items": (
                    f"Only {available_stock} units of {product.name} "
                    "are currently available."
                )
            })

    for color_id, quantity in required_by_color.items():
        color = colors_by_id[color_id]
        available_stock = available_order_stock(
            inventory_by_product.get(color.product_id),
            color,
        )
        if quantity > available_stock:
            raise ValidationError({
                "items": (
                    f"Only {available_stock} units of {color.product.name} "
                    f"({color.name}) are currently available."
                )
            })

    currency = (
        SupplierProfile.objects.order_by("pk")
        .values_list("currency", flat=True)
        .first()
        or "ETB"
    )

    order = WholesaleOrder.objects.create(
        buyer=locked_buyer,
        buyer_company_name=locked_buyer.company_name,
        buyer_reference=buyer_reference,
        status=WholesaleOrder.Status.AWAITING_PAYMENT,
        payment_status=WholesaleOrder.PaymentStatus.PENDING,
        currency=currency,
        subtotal=subtotal,
        total=subtotal,
    )

    for item in items:
        product = products_by_id[item["product_id"]]
        color = colors_by_id.get(item.get("color_id"))
        quantity = item["quantity"]
        unit_price = order_item_price(product, color)

        WholesaleOrderItem.objects.create(
            order=order,
            product=product,
            color=color,
            color_name=color.name if color else "",
            variant_sku=order_variant_sku(product, color),
            product_name=product.name,
            sku=product.sku,
            category_name=product.category.name,
            buyer_product_id=item.get("buyer_product_id", ""),
            quantity=quantity,
            unit_price=unit_price,
            line_total=unit_price * quantity,
        )

    for color_id, quantity in required_by_color.items():
        color = colors_by_id[color_id]
        color.reserved_stock = (color.reserved_stock or 0) + quantity
        color.save(update_fields=["reserved_stock", "updated_at"])

    for product_id, quantity in required_by_product.items():
        inventory = inventory_by_product[product_id]
        inventory.reserved_stock += quantity
        inventory.save(update_fields=["reserved_stock", "updated_at"])

    schedule_purchase_order_notification(order)
    return order, True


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

    _release_order_reservations(order)
    record_order_status_change(order, WholesaleOrder.Status.CANCELLED)
    order.status = WholesaleOrder.Status.CANCELLED
    order.payment_status = WholesaleOrder.PaymentStatus.CANCELLED
    order.save(update_fields=["status", "payment_status", "updated_at"])
    return order


@transaction.atomic
def reject_unpaid_order(order_number, *, changed_by=None):
    order = (
        WholesaleOrder.objects.select_for_update()
        .filter(order_number=order_number)
        .first()
    )
    if not order:
        raise ValidationError({"detail": "This order does not exist."})
    if (
        order.status != WholesaleOrder.Status.AWAITING_PAYMENT
        or order.payment_status != WholesaleOrder.PaymentStatus.PENDING
    ):
        raise ValidationError(
            {"status": "Only unpaid pending orders can be rejected."}
        )
    if order.payments.exists():
        raise ValidationError(
            {"payment": "Orders with a payment attempt cannot be rejected."}
        )

    _release_order_reservations(order)
    record_order_status_change(
        order,
        WholesaleOrder.Status.REJECTED,
        changed_by=changed_by,
    )
    order.status = WholesaleOrder.Status.REJECTED
    order.payment_status = WholesaleOrder.PaymentStatus.CANCELLED
    order.save(update_fields=["status", "payment_status", "updated_at"])
    queue_buyer_order_event(
        order,
        BuyerWebhookEvent.EventType.REJECTED,
    )
    return order


def _release_order_reservations(order):
    items = list(
        WholesaleOrderItem.objects.select_for_update(of=('self',))
        .filter(order=order)
        .select_related("color")
        .order_by("product_id", "color_id")
    )
    product_ids = sorted({
        item.product_id
        for item in items
        if item.product_id and not color_tracks_stock(item.color)
    })
    inventories = list(
        Inventory.objects.select_for_update()
        .filter(product_id__in=product_ids)
        .order_by("product_id")
    )
    inventory_by_product = {inventory.product_id: inventory for inventory in inventories}
    color_ids = sorted({
        item.color_id
        for item in items
        if color_tracks_stock(item.color)
    })
    colors_by_id = {
        color.pk: color
        for color in ProductColor.objects.select_for_update()
        .filter(pk__in=color_ids)
        .order_by("pk")
    }

    for item in items:
        if color_tracks_stock(item.color):
            color = colors_by_id.get(item.color_id)
            if color is None or (color.reserved_stock or 0) < item.quantity:
                raise ValidationError({
                    "inventory": "The order reservation is inconsistent. Contact the supplier before retrying."
                })
            color.reserved_stock -= item.quantity
            color.save(update_fields=["reserved_stock", "updated_at"])
        else:
            inventory = inventory_by_product.get(item.product_id)
            if inventory is None or inventory.reserved_stock < item.quantity:
                raise ValidationError({
                    "inventory": "The order reservation is inconsistent. Contact the supplier before retrying."
                })
            inventory.reserved_stock -= item.quantity
            inventory.save(update_fields=["reserved_stock", "updated_at"])


@transaction.atomic
def ship_order_inventory(order):
    items = list(
        WholesaleOrderItem.objects.select_for_update(of=('self',))
        .filter(order=order)
        .select_related("color")
        .order_by("product_id", "color_id")
    )
    required_by_product = {}
    required_by_color = {}
    for item in items:
        if item.product_id is None:
            raise ValidationError(
                {"inventory": "A product is missing from this order. Contact support."}
            )
        if color_tracks_stock(item.color):
            required_by_color[item.color_id] = (
                required_by_color.get(item.color_id, 0) + item.quantity
            )
        else:
            required_by_product[item.product_id] = (
                required_by_product.get(item.product_id, 0) + item.quantity
            )

    inventories = list(
        Inventory.objects.select_for_update()
        .filter(product_id__in=required_by_product)
        .order_by("product_id")
    )
    inventory_by_product = {inventory.product_id: inventory for inventory in inventories}
    colors_by_id = {
        color.pk: color
        for color in ProductColor.objects.select_for_update()
        .filter(pk__in=required_by_color)
        .order_by("pk")
    }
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
    for color_id, quantity in required_by_color.items():
        color = colors_by_id.get(color_id)
        if (
            color is None
            or color.physical_stock < quantity
            or (color.reserved_stock or 0) < quantity
        ):
            raise ValidationError(
                {"inventory": "The order reservation is inconsistent. Contact the supplier."}
            )
        color.physical_stock -= quantity
        color.reserved_stock -= quantity
        color.save(update_fields=["physical_stock", "reserved_stock", "updated_at"])
