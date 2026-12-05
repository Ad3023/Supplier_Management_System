from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient, APITestCase

from .models import Category, Inventory, Product
from .roles import SUPPLIER_ADMIN_ROLE, SUPPLIER_STAFF_ROLE

User = get_user_model()


class InventoryApiTests(APITestCase):
    def setUp(self):
        admin_group, _ = Group.objects.get_or_create(name=SUPPLIER_ADMIN_ROLE)
        staff_group, _ = Group.objects.get_or_create(name=SUPPLIER_STAFF_ROLE)
        admin = User.objects.create_user(
            username="inventory-admin",
            password="Secure-Inventory-Admin-Passphrase!",
        )
        admin.groups.add(admin_group)
        staff = User.objects.create_user(
            username="inventory-staff",
            password="Secure-Inventory-Staff-Passphrase!",
        )
        staff.groups.add(staff_group)
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=admin)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=staff)
        self.category = Category.objects.create(name="Inventory Category")

    def create_product(self, sku, **extra):
        return Product.objects.create(
            name=f"Product {sku}",
            sku=sku,
            category=self.category,
            wholesale_price="10.00",
            **extra,
        )

    def test_inventory_lists_all_products_without_creating_missing_rows(self):
        self.create_product("NO-STOCK-ROW")
        stocked_product = self.create_product("STOCK-ROW")
        Inventory.objects.create(
            product=stocked_product,
            physical_stock=8,
            reserved_stock=2,
            minimum_stock_level=3,
        )

        response = self.admin_client.get("/api/inventory/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        rows = {row["sku"]: row for row in response.data["results"]}
        self.assertEqual(rows["NO-STOCK-ROW"]["physical_stock"], 0)
        self.assertEqual(rows["NO-STOCK-ROW"]["available_stock"], 0)
        self.assertEqual(rows["NO-STOCK-ROW"]["stock_status"], "out_of_stock")
        self.assertEqual(rows["STOCK-ROW"]["available_stock"], 6)
        self.assertEqual(rows["STOCK-ROW"]["stock_status"], "in_stock")
        self.assertEqual(Inventory.objects.count(), 1)

    def test_inventory_filters_and_stock_updates_preserve_one_row_per_product(self):
        low_stock_product = self.create_product("LOW-STOCK")
        Inventory.objects.create(
            product=low_stock_product,
            physical_stock=12,
            reserved_stock=4,
            minimum_stock_level=8,
        )
        self.create_product("OUT-OF-STOCK")

        low_stock = self.staff_client.get("/api/inventory/?stock_status=low_stock")
        self.assertEqual(low_stock.status_code, 200)
        self.assertEqual(low_stock.data["count"], 1)
        self.assertEqual(low_stock.data["results"][0]["sku"], "LOW-STOCK")

        search = self.staff_client.get("/api/inventory/?search=LOW-STOCK")
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.data["count"], 1)

        updated = self.admin_client.patch(
            f"/api/inventory/{low_stock_product.pk}/",
            {"physical_stock": 20, "minimum_stock_level": 5},
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.data["physical_stock"], 20)
        self.assertEqual(updated.data["reserved_stock"], 4)
        self.assertEqual(updated.data["available_stock"], 16)
        self.assertEqual(updated.data["stock_status"], "in_stock")
        self.assertEqual(Inventory.objects.filter(product=low_stock_product).count(), 1)

        invalid_stock = self.admin_client.patch(
            f"/api/inventory/{low_stock_product.pk}/",
            {"physical_stock": 3},
            format="json",
        )
        self.assertEqual(invalid_stock.status_code, 400)
        self.assertIn("reserved stock", str(invalid_stock.data))

        reserved_edit = self.admin_client.patch(
            f"/api/inventory/{low_stock_product.pk}/",
            {"reserved_stock": 1},
            format="json",
        )
        self.assertEqual(reserved_edit.status_code, 400)

    def test_inventory_requires_supplier_membership_and_valid_filters(self):
        self.assertIn(self.client.get("/api/inventory/").status_code, (401, 403))

        invalid_status = self.admin_client.get(
            "/api/inventory/?stock_status=unknown"
        )
        self.assertEqual(invalid_status.status_code, 400)
