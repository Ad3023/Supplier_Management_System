import csv
import json
from io import BytesIO, StringIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from openpyxl import Workbook, load_workbook
from PIL import Image
from rest_framework.test import APIClient, APITestCase

from .catalog_imports import PRODUCT_IMPORT_HEADERS
from .models import Category, Inventory, Product
from .roles import SUPPLIER_ADMIN_ROLE, SUPPLIER_STAFF_ROLE

User = get_user_model()


class ProductBulkImportTests(APITestCase):
    def setUp(self):
        self.media_directory = TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        admin_group, _ = Group.objects.get_or_create(name=SUPPLIER_ADMIN_ROLE)
        staff_group, _ = Group.objects.get_or_create(name=SUPPLIER_STAFF_ROLE)
        self.admin = User.objects.create_user(
            username="bulk-import-admin",
            password="Secure-Bulk-Import-Admin!",
        )
        self.admin.groups.add(admin_group)
        self.staff = User.objects.create_user(
            username="bulk-import-staff",
            password="Secure-Bulk-Import-Staff!",
        )
        self.staff.groups.add(staff_group)
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)
        self.category = Category.objects.get(name="Computers & Laptops")

    def image_upload(self, filename, color):
        image_buffer = BytesIO()
        Image.new("RGB", (3, 3), color=color).save(image_buffer, format="PNG")
        return SimpleUploadedFile(filename, image_buffer.getvalue(), "image/png")

    def import_row(self, sku, **extra):
        return {
            "client_id": sku,
            "row_number": 2,
            "name": f"Wholesale {sku}",
            "sku": sku,
            "category": str(self.category.pk),
            "category_name": self.category.name,
            "wholesale_price": "125.50",
            "minimum_order_quantity": "5",
            "initial_stock": "12",
            "description": "B2B catalog item",
            "image_filename": "",
            **extra,
        }

    def test_import_template_contains_headers_categories_and_example_rows(self):
        response = self.client.get("/api/products/import-template/")

        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content), data_only=True)
        products = workbook["Products"]
        self.assertEqual(
            tuple(cell.value for cell in products[1]),
            PRODUCT_IMPORT_HEADERS,
        )
        self.assertTrue(str(products["A2"].value).startswith("Example:"))
        self.assertIn(products["B2"].value, (None, ""))
        template_categories = {
            products.cell(row=row, column=3).value
            for row in range(2, products.max_row + 1)
        }
        category_names = {
            workbook["Category Options"].cell(row=row, column=1).value
            for row in range(2, workbook["Category Options"].max_row + 1)
        }
        self.assertIn(self.category.name, category_names)
        self.assertEqual(
            category_names,
            set(Category.objects.filter(is_active=True).values_list("name", flat=True)),
        )
        self.assertEqual(template_categories, category_names)
        self.assertEqual(Product.objects.count(), 0)

    def test_csv_preview_matches_category_without_creating_products(self):
        csv_buffer = StringIO()
        writer = csv.writer(csv_buffer)
        writer.writerow(PRODUCT_IMPORT_HEADERS)
        writer.writerow(
            [
                "Business Laptop",
                "LAPTOP-101",
                self.category.name.upper(),
                "45000.00",
                "2",
                "15",
                "Wholesale laptop",
                "laptop.png",
            ]
        )
        upload = SimpleUploadedFile(
            "products.csv",
            csv_buffer.getvalue().encode("utf-8"),
            "text/csv",
        )

        response = self.client.post(
            "/api/products/import-preview/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["valid_count"], 1)
        self.assertEqual(response.data["rows"][0]["category"], str(self.category.pk))
        self.assertEqual(response.data["rows"][0]["category_name"], self.category.name)
        self.assertEqual(response.data["rows"][0]["image_filename"], "laptop.png")
        self.assertEqual(Product.objects.count(), 0)

    def test_xlsx_preview_validates_category_and_numeric_fields(self):
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.append(PRODUCT_IMPORT_HEADERS)
        worksheet.append(
            [
                "Business Laptop",
                "LAPTOP-XLSX",
                self.category.name,
                45000,
                2,
                15,
                "Wholesale laptop",
                "",
            ]
        )
        workbook_buffer = BytesIO()
        workbook.save(workbook_buffer)
        upload = SimpleUploadedFile(
            "products.xlsx",
            workbook_buffer.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        valid = self.client.post(
            "/api/products/import-preview/",
            {"file": upload},
            format="multipart",
        )
        self.assertEqual(valid.status_code, 200, valid.data)
        self.assertEqual(valid.data["valid_count"], 1)

        invalid_rows = [
            self.import_row("NEGATIVE-STOCK", initial_stock="-1"),
            self.import_row(
                "UNKNOWN-CATEGORY",
                category="missing-category",
                category_name="Unregistered category",
            ),
        ]
        invalid = self.client.post(
            "/api/products/import-preview/",
            {"rows": json.dumps(invalid_rows)},
            format="multipart",
        )
        self.assertEqual(invalid.status_code, 200, invalid.data)
        self.assertEqual(invalid.data["invalid_count"], 2)
        self.assertIn("initial_stock", invalid.data["rows"][0]["errors"])
        self.assertIn("category", invalid.data["rows"][1]["errors"])
        self.assertEqual(Product.objects.count(), 0)

    def test_bulk_import_creates_inactive_products_inventory_and_separate_images(self):
        rows = [self.import_row("LAPTOP-201"), self.import_row("LAPTOP-202")]
        response = self.client.post(
            "/api/products/bulk-import/",
            {
                "rows": json.dumps(rows),
                "image_0": self.image_upload("laptop-one.png", (10, 20, 30)),
                "image_1": self.image_upload("laptop-two.png", (40, 50, 60)),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["imported_count"], 2)
        self.assertEqual(response.data["failed_count"], 0)
        products = list(Product.objects.order_by("sku"))
        self.assertEqual([product.status for product in products], ["inactive", "inactive"])
        self.assertEqual([product.sku for product in products], ["LAPTOP-201", "LAPTOP-202"])
        self.assertNotEqual(products[0].image.name, products[1].image.name)
        self.assertTrue(all(product.image.storage.exists(product.image.name) for product in products))
        self.assertEqual(Inventory.objects.count(), 2)
        self.assertEqual(
            list(Inventory.objects.order_by("product__sku").values_list("physical_stock", flat=True)),
            [12, 12],
        )
        active_products = self.client.get("/api/products/?status=active")
        self.assertEqual(active_products.data["count"], 0)
        inactive_products = self.client.get("/api/products/?status=inactive")
        self.assertEqual(inactive_products.data["count"], 2)

    def test_duplicate_skus_and_invalid_rows_fail_while_valid_rows_import(self):
        duplicate_rows = [
            self.import_row("DUPLICATE-1"),
            self.import_row("duplicate-1", row_number=3),
            self.import_row("VALID-1", row_number=4),
        ]
        response = self.client.post(
            "/api/products/bulk-import/",
            {"rows": json.dumps(duplicate_rows)},
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["imported_count"], 1)
        self.assertEqual(response.data["failed_count"], 2)
        self.assertTrue(
            all("sku" in row["errors"] for row in response.data["failed_rows"])
        )
        self.assertEqual(Product.objects.count(), 1)
        self.assertEqual(Product.objects.get().sku, "VALID-1")

    def test_existing_sku_and_invalid_price_are_reported_without_duplicate_records(self):
        Product.objects.create(
            name="Existing catalog item",
            sku="EXISTING-1",
            category=self.category,
            wholesale_price="50.00",
            minimum_order_quantity=1,
        )
        rows = [
            self.import_row("existing-1"),
            self.import_row("BAD-PRICE", wholesale_price="0"),
        ]

        response = self.client.post(
            "/api/products/bulk-import/",
            {"rows": json.dumps(rows)},
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["imported_count"], 0)
        self.assertEqual(response.data["failed_count"], 2)
        self.assertEqual(Product.objects.count(), 1)
        self.assertTrue(all(row["errors"] for row in response.data["failed_rows"]))

    def test_import_never_decreases_existing_inventory(self):
        existing = Product.objects.create(
            name="Existing catalog item",
            sku="STOCK-UNCHANGED",
            category=self.category,
            wholesale_price="50.00",
            minimum_order_quantity=1,
        )
        inventory = Inventory.objects.create(product=existing, physical_stock=24)

        response = self.client.post(
            "/api/products/bulk-import/",
            {"rows": json.dumps([self.import_row("NEW-IMPORT-ITEM")])},
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        inventory.refresh_from_db()
        self.assertEqual(inventory.physical_stock, 24)
        imported = Product.objects.get(sku="NEW-IMPORT-ITEM")
        self.assertEqual(imported.inventory.physical_stock, 12)

    def test_only_supplier_admin_can_bulk_import_products(self):
        staff_client = APIClient()
        staff_client.force_authenticate(user=self.staff)

        response = staff_client.post(
            "/api/products/bulk-import/",
            {"rows": json.dumps([self.import_row("STAFF-IMPORT")])},
            format="multipart",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Product.objects.count(), 0)

    def test_preview_requires_authentication_and_csv_requires_expected_columns(self):
        anonymous = APIClient()
        denied = anonymous.get("/api/products/import-template/")
        self.assertIn(denied.status_code, (401, 403))

        upload = SimpleUploadedFile("bad.csv", b"Product Name,SKU\nItem,SKU-1\n", "text/csv")
        invalid = self.client.post(
            "/api/products/import-preview/",
            {"file": upload},
            format="multipart",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("Missing required columns", str(invalid.data))

    def test_staff_can_preview_import_rows(self):
        staff_client = APIClient()
        staff_client.force_authenticate(user=self.staff)
        response = staff_client.post(
            "/api/products/import-preview/",
            {"rows": json.dumps([self.import_row("STAFF-1")])},
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["valid_count"], 1)
