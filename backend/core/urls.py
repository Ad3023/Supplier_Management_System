
from django.urls import path

from .auth_views import (
    CurrentUserView,
    EmailVerificationConfirmView,
    EmailVerificationRequestView,
    LoginView,
    LogoutView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    ProtectedView,
    RegisterView,
    SupplierInvitationAcceptView,
    SupplierInvitationCreateView,
    csrf_cookie,
)
from .catalog_views import (
    CategoryDetailView,
    CategoryListCreateView,
    PublicCategoryListView,
    PublicProductDetailView,
    PublicProductListView,
    ProductColorListCreateView,
    ProductColorDetailView,
    ProductDetailView,
    ProductListCreateView,
)
from .catalog_import_views import (
    ProductBulkImportView,
    ProductImportPreviewView,
    ProductImportTemplateView,
)
from .buyer_api_order_views import (
    BuyerAPIOrderListCreateView,
    BuyerAPIOrderDetailView,
    BuyerAPIOrderStatusView,
    BuyerAPIOrderHistoryView,
    BuyerAPIOrderDeliveryView,
    BuyerAPIOrderCancelView,
    BuyerAPIOrderPaymentInitializeView,
    BuyerAPIOrderPaymentVerifyView,
)
from .buyer_api_views import (
    BuyerAPIIdentityView,
    BuyerAPICategoryListView,
    BuyerAPIProductListView,
    BuyerAPIProductDetailView,
    BuyerAPICartView,
    BuyerAPICartItemDetailView,
)
from .buyer_api_webhook_views import BuyerAPIWebhookConfigView
from .buyer_views import (
    BuyerIntegrationIdentityView,
    BuyerRegistrationView,
    BuyerRegistrationVerifyView,
    BuyerRegistrationResendView,
    BusinessBuyerDetailView,
    BusinessBuyerListView,
    BusinessBuyerReviewView,
    BusinessBuyerRotateKeyView,
)
from .buyer_account_views import (
    BuyerAccountActivationView,
    BuyerCartItemDetailView,
    BuyerCartView,
    BuyerCurrentUserView,
    BuyerGenerateAPIKeyView,
    BuyerRevokeAPIKeyView,
    BuyerLoginView,
    BuyerLogoutView,
)
from .notification_views import (
    AdminNotificationListView,
    AdminNotificationMarkReadView,
)
from .order_views import (
    BuyerOrderCancelView,
    BuyerOrderDetailView,
    BuyerOrderListCreateView,
    SupplierOrderDetailView,
    SupplierOrderListView,
    SupplierOrderShipWithQRView,
    SupplierOrderGenerateDeliveryQRView,
    SupplierOrderDeliveryQRView,
    BuyerDeliveryQRPreviewView,
    BuyerDeliveryQRConfirmView,
    BuyerAPIDeliveryQRPreviewView,
    BuyerAPIDeliveryQRConfirmView,
)
from .payment_views import (
    BuyerOrderPaymentInitializeView,
    BuyerOrderPaymentVerifyView,
    ChapaCallbackView,
    ChapaWebhookView,
)
from .profile_views import SupplierProfileView
from .report_views import ReportsAnalyticsView
from .promotion_views import (
    PromotionDetailView,
    PromotionListCreateView,
    PublicPromotionListView,
)
from .user_views import SupplierUserListView, SupplierUserRoleView
from .inventory_views import InventoryDetailView, InventoryListView
from .views import HealthCheckView


urlpatterns = [
    # External business buyer API (API-key authentication)
    path("buyer-api/v1/me/", BuyerAPIIdentityView.as_view(), name="buyer-api-me"),
    path("buyer-api/v1/categories/", BuyerAPICategoryListView.as_view(), name="buyer-api-categories"),
    path("buyer-api/v1/products/", BuyerAPIProductListView.as_view(), name="buyer-api-products"),
    path("buyer-api/v1/products/<int:pk>/", BuyerAPIProductDetailView.as_view(), name="buyer-api-product-detail"),
    path("buyer-api/v1/cart/", BuyerAPICartView.as_view(), name="buyer-api-cart"),
    path("buyer-api/v1/cart/items/<int:item_id>/", BuyerAPICartItemDetailView.as_view(), name="buyer-api-cart-item-detail"),
    path("buyer-api/v1/webhook/", BuyerAPIWebhookConfigView.as_view(), name="buyer-api-webhook-config"),

    path("health/", HealthCheckView.as_view(), name="health"),
    path("auth/csrf/", csrf_cookie, name="auth-csrf"),
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path(
        "auth/invitations/",
        SupplierInvitationCreateView.as_view(),
        name="auth-supplier-invitation-create",
    ),
    path(
        "auth/invitations/accept/",
        SupplierInvitationAcceptView.as_view(),
        name="auth-supplier-invitation-accept",
    ),
    path(
        "auth/email-verification/request/",
        EmailVerificationRequestView.as_view(),
        name="auth-email-verification-request",
    ),
    path(
        "auth/email-verification/confirm/",
        EmailVerificationConfirmView.as_view(),
        name="auth-email-verification-confirm",
    ),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", CurrentUserView.as_view(), name="auth-current-user"),
    path("auth/protected/", ProtectedView.as_view(), name="auth-protected"),
    path(
        "auth/password-reset/",
        PasswordResetRequestView.as_view(),
        name="auth-password-reset",
    ),
    path(
        "auth/password-reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="auth-password-reset-confirm",
    ),
    path("auth/users/", SupplierUserListView.as_view(), name="auth-users"),
    path(
        "auth/users/<int:user_id>/role/",
        SupplierUserRoleView.as_view(),
        name="auth-user-role",
    ),
    path(
        "supplier-profile/",
        SupplierProfileView.as_view(),
        name="supplier-profile",
    ),
    path(
        "store/categories/",
        PublicCategoryListView.as_view(),
        name="public-category-list",
    ),
    path(
        "store/products/",
        PublicProductListView.as_view(),
        name="public-product-list",
    ),
    path(
        "store/promotions/",
        PublicPromotionListView.as_view(),
        name="public-promotion-list",
    ),
    path(
        "store/products/<int:pk>/",
        PublicProductDetailView.as_view(),
        name="public-product-detail",
    ),
    path("categories/", CategoryListCreateView.as_view(), name="category-list"),
    path("categories/<int:pk>/", CategoryDetailView.as_view(), name="category-detail"),
    path("products/", ProductListCreateView.as_view(), name="product-list"),
    path(
        "products/import-template/",
        ProductImportTemplateView.as_view(),
        name="product-import-template",
    ),
    path(
        "products/import-preview/",
        ProductImportPreviewView.as_view(),
        name="product-import-preview",
    ),
    path(
        "products/bulk-import/",
        ProductBulkImportView.as_view(),
        name="product-bulk-import",
    ),
    path("products/<int:product_pk>/colors/", ProductColorListCreateView.as_view(), name="product-color-list"),
    path("products/<int:product_pk>/colors/<int:pk>/", ProductColorDetailView.as_view(), name="product-color-detail"),
    path("products/<int:pk>/", ProductDetailView.as_view(), name="product-detail"),
    path("promotions/", PromotionListCreateView.as_view(), name="promotion-list"),
    path(
        "promotions/<int:pk>/",
        PromotionDetailView.as_view(),
        name="promotion-detail",
    ),
    path("inventory/", InventoryListView.as_view(), name="inventory-list"),
    path(
        "inventory/<int:product_id>/",
        InventoryDetailView.as_view(),
        name="inventory-detail",
    ),

    # Business buyer management
    path(
        "business-buyers/register/",
        BuyerRegistrationView.as_view(),
        name="business-buyer-register",
    ),
    path(
        "business-buyers/verify-email/",
        BuyerRegistrationVerifyView.as_view(),
        name="business-buyer-verify-email",
    ),
    path(
        "business-buyers/resend-verification/",
        BuyerRegistrationResendView.as_view(),
        name="business-buyer-resend-verification",
    ),
    path(
        "business-buyers/",
        BusinessBuyerListView.as_view(),
        name="business-buyer-list",
    ),
    path(
        "business-buyers/<int:buyer_id>/",
        BusinessBuyerDetailView.as_view(),
        name="business-buyer-detail",
    ),
    path(
        "business-buyers/<int:buyer_id>/review/",
        BusinessBuyerReviewView.as_view(),
        name="business-buyer-review",
    ),
    path(
        "business-buyers/<int:buyer_id>/rotate-api-key/",
        BusinessBuyerRotateKeyView.as_view(),
        name="business-buyer-rotate-api-key",
    ),

    # Admin notifications
    path(
        "admin-notifications/",
        AdminNotificationListView.as_view(),
        name="admin-notification-list",
    ),
    path(
        "admin-notifications/<int:notification_id>/read/",
        AdminNotificationMarkReadView.as_view(),
        name="admin-notification-mark-read",
    ),

    # Buyer integration and authentication
    path(
        "buyer-integration/me/",
        BuyerIntegrationIdentityView.as_view(),
        name="buyer-integration-identity",
    ),
    path(
        "buyer-auth/activate/",
        BuyerAccountActivationView.as_view(),
        name="buyer-activate",
    ),
    path("buyer-auth/login/", BuyerLoginView.as_view(), name="buyer-login"),
    path("buyer-auth/logout/", BuyerLogoutView.as_view(), name="buyer-logout"),
    path("buyer-auth/me/", BuyerCurrentUserView.as_view(), name="buyer-current-user"),
    path("buyer-auth/api-key/", BuyerGenerateAPIKeyView.as_view(), name="buyer-generate-api-key"),
    path(
        "buyer-auth/api-key/revoke/",
        BuyerRevokeAPIKeyView.as_view(),
        name="buyer-revoke-api-key",
    ),
    path("buyer/cart/", BuyerCartView.as_view(), name="buyer-cart"),
    path(
        "buyer/cart/items/<int:item_id>/",
        BuyerCartItemDetailView.as_view(),
        name="buyer-cart-item-detail",
    ),

    # External buyer API orders and payments
    path("buyer-api/v1/orders/", BuyerAPIOrderListCreateView.as_view(), name="buyer-api-orders"),
    path(
        "buyer-api/v1/orders/<uuid:order_number>/",
        BuyerAPIOrderDetailView.as_view(),
        name="buyer-api-order-detail",
    ),
    path(
        "buyer-api/v1/orders/<uuid:order_number>/status/",
        BuyerAPIOrderStatusView.as_view(),
        name="buyer-api-order-status",
    ),
    path(
        "buyer-api/v1/orders/<uuid:order_number>/history/",
        BuyerAPIOrderHistoryView.as_view(),
        name="buyer-api-order-history",
    ),
    path(
        "buyer-api/v1/orders/<uuid:order_number>/delivery/",
        BuyerAPIOrderDeliveryView.as_view(),
        name="buyer-api-order-delivery",
    ),
    path(
        "buyer-api/v1/orders/<uuid:order_number>/cancel/",
        BuyerAPIOrderCancelView.as_view(),
        name="buyer-api-order-cancel",
    ),
    path(
        "buyer-api/v1/orders/<uuid:order_number>/payment/initialize/",
        BuyerAPIOrderPaymentInitializeView.as_view(),
        name="buyer-api-order-payment-initialize",
    ),
    path(
        "buyer-api/v1/orders/<uuid:order_number>/payment/verify/",
        BuyerAPIOrderPaymentVerifyView.as_view(),
        name="buyer-api-order-payment-verify",
    ),

    # Reports and analytics
    path("reports/analytics/", ReportsAnalyticsView.as_view(), name="reports-analytics"),

    path(
        "orders/<uuid:order_number>/ship-with-qr/",
        SupplierOrderShipWithQRView.as_view(),
        name="supplier-order-ship-with-qr",
    ),
    path(
        "orders/<uuid:order_number>/delivery-qr/generate/",
        SupplierOrderGenerateDeliveryQRView.as_view(),
        name="supplier-order-generate-delivery-qr",
    ),
    path(
        "orders/<uuid:order_number>/delivery-qr/",
        SupplierOrderDeliveryQRView.as_view(),
        name="supplier-order-delivery-qr",
    ),
    path(
        "buyer/delivery/<str:token>/",
        BuyerDeliveryQRPreviewView.as_view(),
        name="buyer-delivery-qr-preview",
    ),
    path(
        "buyer/delivery/<str:token>/confirm/",
        BuyerDeliveryQRConfirmView.as_view(),
        name="buyer-delivery-qr-confirm",
    ),
    # Orders
    path("orders/", SupplierOrderListView.as_view(), name="supplier-order-list"),
    path(
        "orders/<uuid:order_number>/",
        SupplierOrderDetailView.as_view(),
        name="supplier-order-detail",
    ),
    path("buyer/orders/", BuyerOrderListCreateView.as_view(), name="buyer-order-list"),
    path(
        "buyer/orders/<uuid:order_number>/",
        BuyerOrderDetailView.as_view(),
        name="buyer-order-detail",
    ),
    path(
        "buyer/orders/<uuid:order_number>/cancel/",
        BuyerOrderCancelView.as_view(),
        name="buyer-order-cancel",
    ),
    path(
        "buyer/orders/<uuid:order_number>/payment/initialize/",
        BuyerOrderPaymentInitializeView.as_view(),
        name="buyer-order-payment-initialize",
    ),
    path(
        "buyer/orders/<uuid:order_number>/payment/verify/",
        BuyerOrderPaymentVerifyView.as_view(),
        name="buyer-order-payment-verify",
    ),

    # Chapa payments
    path(
        "payments/chapa/callback/",
        ChapaCallbackView.as_view(),
        name="chapa-callback",
    ),
    path(
        "payments/chapa/webhook/",
        ChapaWebhookView.as_view(),
        name="chapa-webhook",
    ),

path(
    "buyer-api/v1/delivery/<str:token>/",
    BuyerAPIDeliveryQRPreviewView.as_view(),
    name="buyer-api-delivery-qr-preview",
),
path(
    "buyer-api/v1/delivery/<str:token>/confirm/",
    BuyerAPIDeliveryQRConfirmView.as_view(),
    name="buyer-api-delivery-qr-confirm",
),
]



