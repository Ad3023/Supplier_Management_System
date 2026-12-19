QR product-level delivery labels patch

Changes:
- Generate/restore one recoverable QR label per WholesaleOrderItem (product line), not one per unit.
- QR preview includes the product quantity.
- Explicit buyer confirmation marks the full shipped quantity for that product as delivered.
- Other products in the same order remain pending until their own QR is confirmed.
- Existing active QR tokens are reused where recoverable; existing QR encryption key and authentication are unchanged.
- Supplier label displays Quantity instead of Unit number.

Files to overwrite at the project root:
- backend/core/order_views.py
- frontend/src/pages/SupplierOrdersPage.jsx

No model schema change or migration is included.

Important verification limitation:
The supplied ZIP did not include the buyer-side QR scan page, so its display text/image layout was not modified. The preview API now supplies `quantity` for that page to display.
