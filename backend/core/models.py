import uuid

from django.core.validators import MinValueValidator

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from core.storage import ProductImageStorage


class SupplierProfile(models.Model):
    profile_key = models.CharField(max_length=16, unique=True, default="primary", editable=False)
    legal_name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255, blank=True)
    registration_number = models.CharField(max_length=100, blank=True)
    tax_id = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    website = models.URLField(blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, blank=True)
    currency = models.CharField(max_length=3, default="ETB")
    description = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_supplier_profiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.display_name or self.legal_name


class BusinessBuyer(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    company_name = models.CharField(max_length=255)
    registration_number = models.CharField(max_length=100, blank=True)
    tax_id = models.CharField(max_length=100, blank=True)
    contact_name = models.CharField(max_length=255)
    email = models.EmailField()
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="business_buyer_account",
    )
    activation_token_hash = models.CharField(max_length=128, blank=True)
    activation_token_expires_at = models.DateTimeField(null=True, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    website = models.URLField(blank=True)
    api_base_url = models.URLField(blank=True, max_length=500)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    api_key_prefix = models.CharField(
        max_length=16,
        unique=True,
        null=True,
        blank=True,
    )
    api_key_hash = models.CharField(max_length=128, blank=True)
    api_key_last_rotated_at = models.DateTimeField(null=True, blank=True)
    webhook_url = models.URLField(blank=True, max_length=500)
    webhook_secret_nonce = models.CharField(max_length=64, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_business_buyers",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_business_buyers",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["company_name", "id"]

    def __str__(self):
        return self.company_name


class BuyerRegistrationVerification(models.Model):
    """
    Temporarily stores business buyer registration details
    until the buyer successfully verifies their email.
    """

    company_name = models.CharField(max_length=255)
    contact_name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=40)
    city = models.CharField(max_length=100)
    country = models.CharField(max_length=100)
    address = models.TextField(blank=True)

    # Store only a Django password hash, never a plain-text password.
    password_hash = models.CharField(max_length=128)

    # Store only the hashed six-digit OTP.
    otp_hash = models.CharField(max_length=128, blank=True)

    expires_at = models.DateTimeField(null=True, blank=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["expires_at"]),
        ]

    def __str__(self):
        return f"{self.company_name} - {self.email}"


class BuyerCart(models.Model):
    buyer = models.OneToOneField(
        BusinessBuyer,
        on_delete=models.CASCADE,
        related_name="cart",
    )
    updated_at = models.DateTimeField(auto_now=True)


class BuyerCartItem(models.Model):
    cart = models.ForeignKey(
        BuyerCart,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        "Product",
        on_delete=models.CASCADE,
        related_name="buyer_cart_items",
    )
    color = models.ForeignKey(
        "ProductColor",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="buyer_cart_items",
    )
    quantity = models.PositiveIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "product"],
                condition=Q(color__isnull=True),
                name="core_cart_item_unique_no_color",
            ),
            models.UniqueConstraint(
                fields=["cart", "product", "color"],
                condition=Q(color__isnull=False),
                name="core_cart_item_unique_color",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="core_buyer_cart_item_quantity_positive",
            ),
        ]


class SupplierEmailVerification(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="supplier_email_verification",
    )
    verified_email = models.EmailField(blank=True)
    token_hash = models.CharField(max_length=128, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Email verification for user {self.user_id}"


class SupplierInvitation(models.Model):
    email = models.EmailField(unique=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="supplier_invitations",
    )
    token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Supplier invitation for {self.email}"


class Category(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_product_categories",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="core_category_name_ci_unique"),
        ]

    def __str__(self):
        return self.name


class Product(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    name = models.CharField(max_length=255)
    name_am = models.CharField(max_length=255, blank=True)
    brand = models.CharField(max_length=150, blank=True)
    tags = models.CharField(max_length=500, blank=True)
    discount_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    sku = models.CharField(max_length=64)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    description = models.TextField(blank=True)
    wholesale_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    minimum_order_quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    image = models.ImageField(
        upload_to="products/",
        storage=ProductImageStorage(),
        max_length=500,
        blank=True,
        null=True,
    )
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    is_published = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_supplier_products",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(Lower("sku"), name="core_product_sku_ci_unique"),
            models.CheckConstraint(
                condition=Q(wholesale_price__gte=0),
                name="core_product_wholesale_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(minimum_order_quantity__gte=1),
                name="core_product_minimum_quantity_positive",
            ),
        ]

    @property
    def effective_price(self):
        """Return the buyer price, applying a valid discount when available."""
        if self.discount_price is not None:
            return self.discount_price
        return self.wholesale_price

    def __str__(self):
        return f"{self.name} ({self.sku})"


class ProductColor(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="colors",
    )
    name = models.CharField(max_length=50)
    sku = models.CharField(max_length=64, blank=True)
    size = models.CharField(max_length=50, blank=True)
    wholesale_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    physical_stock = models.PositiveIntegerField(null=True, blank=True)
    reserved_stock = models.PositiveIntegerField(null=True, blank=True)
    image = models.ImageField(
        upload_to="product-colors/",
        storage=ProductImageStorage(),
        max_length=500,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "product",
                name="core_product_color_name_ci_unique",
            ),
            models.UniqueConstraint(
                Lower("sku"),
                "product",
                condition=~Q(sku=""),
                name="core_color_sku_ci_unique",
            ),
            models.CheckConstraint(
                condition=(
                    Q(physical_stock__isnull=True)
                        & Q(reserved_stock__isnull=True)
                        | (
                            Q(physical_stock__isnull=False)
                            & Q(reserved_stock__lte=F("physical_stock"))
                        )
                ),
                name="core_color_reserved_lte_stock",
            ),
        ]

    @property
    def effective_price(self):
        return self.wholesale_price or self.product.effective_price

    @property
    def available_stock(self):
        if self.physical_stock is not None:
            return self.physical_stock - (self.reserved_stock or 0)
        try:
            return self.product.inventory.available_stock
        except Inventory.DoesNotExist:
            return 0

    def __str__(self):
        return f"{self.product.name} - {self.name}"


class Promotion(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    offer_text = models.CharField(max_length=300, blank=True)
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="promotions",
        null=True,
        blank=True,
    )
    banner_image = models.ImageField(upload_to="promotions/", blank=True, null=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=False, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_supplier_promotions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "id"]

    def __str__(self):
        return self.title


class Inventory(models.Model):
    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        related_name="inventory",
    )
    physical_stock = models.PositiveIntegerField(default=0)
    reserved_stock = models.PositiveIntegerField(default=0)
    minimum_stock_level = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(reserved_stock__lte=F("physical_stock")),
                name="core_inventory_reserved_lte_physical",
            ),
        ]

    @property
    def available_stock(self):
        return self.physical_stock - self.reserved_stock

    def __str__(self):
        return f"Inventory for {self.product.sku}"


class WholesaleOrder(models.Model):
    class Status(models.TextChoices):
        AWAITING_PAYMENT = "awaiting_payment", "Awaiting payment"
        CONFIRMED = "confirmed", "Confirmed"
        PROCESSING = "processing", "Processing"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"
        REFUND_REQUIRED = "refund_required", "Refund required"

    order_number = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    buyer = models.ForeignKey(
        BusinessBuyer,
        on_delete=models.PROTECT,
        related_name="wholesale_orders",
    )
    buyer_company_name = models.CharField(max_length=255)
    buyer_reference = models.UUIDField(
        null=True,
        blank=True,
        db_index=True,
        help_text="The order UUID from the buyer's system for idempotency."
    )
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.AWAITING_PAYMENT,
        db_index=True,
    )
    payment_status = models.CharField(
        max_length=16,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
        db_index=True,
    )
    currency = models.CharField(max_length=3, default="ETB")
    subtotal = models.DecimalField(max_digits=30, decimal_places=2)
    total = models.DecimalField(max_digits=30, decimal_places=2)
    tracking_carrier = models.CharField(max_length=100, blank=True)
    tracking_number = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "buyer_reference"],
                name="core_unique_buyer_reference",
            ),
        ]

    def __str__(self):
        return f"Order {self.order_number}"


class WholesaleOrderItem(models.Model):
    order = models.ForeignKey(
        WholesaleOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wholesale_order_items",
    )
    product_name = models.CharField(max_length=255)
    sku = models.CharField(max_length=64)
    category_name = models.CharField(max_length=100)
    color = models.ForeignKey(
        ProductColor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )
    color_name = models.CharField(max_length=50, blank=True)
    variant_sku = models.CharField(max_length=64, blank=True)
    buyer_product_id = models.CharField(
        max_length=64,
        blank=True,
        help_text="The product ID from the buyer's system for cross-reference."
    )
    quantity = models.PositiveIntegerField()
    shipped_quantity = models.PositiveIntegerField(default=0)
    delivered_quantity = models.PositiveIntegerField(default=0)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=24, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="core_wholesale_order_item_quantity_positive",
            ),
        ]


class WholesaleOrderDeliveryToken(models.Model):
    item = models.ForeignKey(
        WholesaleOrderItem,
        on_delete=models.CASCADE,
        related_name="delivery_tokens",
    )
    unit_number = models.PositiveIntegerField()
    token_hash = models.CharField(max_length=64, unique=True)
    encrypted_token = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="confirmed_order_deliveries",
    )

    class Meta:
        ordering = ["item_id", "unit_number", "id"]
        indexes = [
            models.Index(
                fields=["item", "used_at", "revoked_at"],
                name="core_delivery_token_state_idx",
            ),
        ]

    def __str__(self):
        return f"Delivery QR for item {self.item_id}, unit {self.unit_number}"


class WholesaleOrderStatusHistory(models.Model):
    order = models.ForeignKey(
        WholesaleOrder,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.CharField(max_length=24, blank=True)
    to_status = models.CharField(max_length=24)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="changed_wholesale_order_statuses",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class BuyerWebhookEvent(models.Model):
    class EventType(models.TextChoices):
        APPROVED = "order.approved", "Order approved"
        SHIPPED = "order.shipped", "Order shipped"
        DELIVERED = "order.delivered", "Order delivered"
        REJECTED = "order.rejected", "Order rejected"

    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    buyer = models.ForeignKey(
        BusinessBuyer,
        on_delete=models.CASCADE,
        related_name="webhook_events",
    )
    order = models.ForeignKey(
        WholesaleOrder,
        on_delete=models.CASCADE,
        related_name="webhook_events",
    )
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    target_url = models.URLField(blank=True, max_length=500)
    signing_nonce = models.CharField(max_length=64, blank=True)
    payload = models.JSONField()
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)
    next_attempt_at = models.DateTimeField(auto_now_add=True, db_index=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["delivered_at", "next_attempt_at"]),
        ]


class WholesalePayment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    order = models.ForeignKey(
        WholesaleOrder,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    tx_ref = models.CharField(max_length=80, unique=True)
    provider_reference = models.CharField(max_length=120, blank=True)
    checkout_url = models.URLField(max_length=2000, blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Chapa payment {self.tx_ref}"


class AdminNotification(models.Model):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_notifications",
    )
    buyer = models.ForeignKey(
        BusinessBuyer,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="admin_notifications",
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    link = models.CharField(max_length=500, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title