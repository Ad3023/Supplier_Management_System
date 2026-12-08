from importlib import import_module
from io import BytesIO
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient, APITestCase

from .models import Category, Inventory, Product
from .roles import SUPPLIER_ADMIN_ROLE, SUPPLIER_STAFF_ROLE

User = get_user_model()

DEFAULT_CATEGORY_NAMES = {
    "Computers & Laptops",
    "Computer Accessories",
    "Printers & Scanners",
    "Mobile Phones & Tablets",
    "Networking Equipment",
    "Office Electronics",
    "Office Furniture",
    "Stationery & Office Supplies",
    "Electrical Equipment",
    "Home Appliances",
    "Industrial Equipment",
    "Construction Materials",
    "Safety Equipment",
    "Cleaning Supplies",
    "Packaging Materials",
    "Hardware & Tools",
    "Clothing & Uniforms",
    "Food & Beverages",
}


class CatalogApiTests(APITestCase):
    def setUp(self):
        self.media_directory = TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        admin_group, _ = Group.objects.get_or_create(name=SUPPLIER_ADMIN_ROLE)
        staff_group, _ = Group.objects.get_or_create(name=SUPPLIER_STAFF_ROLE)
        self.admin = User.objects.create_user(
            username="catalog-admin",
            password="Secure-Catalog-Admin-Passphrase!",
        )
        self.admin.groups.add(admin_group)
        self.staff = User.objects.create_user(
            username="catalog-staff",
            password="Secure-Catalog-Staff-Passphrase!",
        )
        self.staff.groups.add(staff_group)
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=self.staff)

    def png_upload(self, filename="catalog-item.png"):
        image_buffer = BytesIO()
        Image.new("RGB", (2, 2), color=(18, 35, 84)).save(image_buffer, format="PNG")
        return SimpleUploadedFile(
            filename,
            image_buffer.getvalue(),
            content_type="image/png",
        )

    def create_category(self, name="Office Supplies", **extra):
        return Category.objects.create(name=name, **extra)

    def create_product(self, category, **extra):
        values = {
            "name": "A4 Paper",
            "sku": "PAPER-A4",
            "wholesale_price": "125.00",
            "minimum_order_quantity": 10,
        }
        values.update(extra)
        return Product.objects.create(category=category, **values)

    def test_default_category_initialization_is_idempotent_and_preserves_existing(self):
        category = Category.objects.get(name="Computers & Laptops")
        category.is_active = False
        category.save(update_fields=["is_active"])
        existing_count = Category.objects.count()

        migration = import_module("core.migrations.0005_default_product_categories")
        migration.create_default_categories(
            apps,
            SimpleNamespace(connection=connection),
        )

        category.refresh_from_db()
        self.assertEqual(Category.objects.count(), existing_count)
        self.assertFalse(category.is_active)

    def test_category_create_search_update_activation_and_duplicate_protection(self):
        created = self.admin_client.post(
            "/api/categories/",
            {"name": "Packaging", "description": "Cartons and packaging"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        category_id = created.data["id"]

        duplicate = self.admin_client.post(
            "/api/categories/",
            {"name": " packaging "},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)

        filtered = self.staff_client.get("/api/categories/?search=pack")
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.data["count"], 2)
        self.assertEqual(
            {category["name"] for category in filtered.data["results"]},
            {"Packaging", "Packaging Materials"},
        )

        updated = self.admin_client.patch(
            f"/api/categories/{category_id}/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertFalse(updated.data["is_active"])
        self.assertEqual(
            self.staff_client.get("/api/categories/?is_active=true").data["count"],
            len(DEFAULT_CATEGORY_NAMES),
        )

    def test_product_image_crud_stock_search_filter_and_category_delete_protection(self):
        category = self.create_category()
        response = self.admin_client.post(
            "/api/products/",
            {
                "name": "A4 Paper",
                "sku": "paper-a4",
                "category": str(category.pk),
                "description": "Wholesale paper reams",
                "wholesale_price": "125.00",
                "minimum_order_quantity": "10",
                "initial_stock": "25",
                "image": self.png_upload(),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["sku"], "PAPER-A4")
        self.assertEqual(response.data["category_name"], category.name)
        self.assertEqual(response.data["physical_stock"], 25)
        self.assertEqual(response.data["reserved_stock"], 0)
        self.assertEqual(response.data["available_stock"], 25)
        self.assertTrue(response.data["image"])
        product_id = response.data["id"]
        inventory = Inventory.objects.get(product_id=product_id)
        self.assertEqual(Inventory.objects.filter(product_id=product_id).count(), 1)
        inventory.reserved_stock = 5
        inventory.save()
        product = Product.objects.get(pk=product_id)
        old_image_name = product.image.name
        self.assertTrue(product.image.storage.exists(old_image_name))
        image_path = urlsplit(response.data["image"]).path
        self.assertIn("/media/products/", image_path)
        with product.image.open("rb") as uploaded_image:
            self.assertTrue(uploaded_image.read())

        filtered = self.staff_client.get(
            f"/api/products/?search=paper&category={category.pk}&status=active"
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.data["count"], 1)

        duplicate_sku = self.admin_client.post(
            "/api/products/",
            {
                "name": "Duplicate SKU",
                "sku": "PAPER-A4",
                "category": category.pk,
                "wholesale_price": "20.00",
                "minimum_order_quantity": 1,
            },
            format="json",
        )
        self.assertEqual(duplicate_sku.status_code, 400)

        details = self.staff_client.get(f"/api/products/{product_id}/")
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.data["description"], "Wholesale paper reams")
        self.assertEqual(details.data["available_stock"], 20)

        replaced_image = self.admin_client.patch(
            f"/api/products/{product_id}/",
            {"image": self.png_upload("replacement.png")},
            format="multipart",
        )
        self.assertEqual(replaced_image.status_code, 200, replaced_image.data)
        product.refresh_from_db()
        self.assertNotEqual(product.image.name, old_image_name)
        self.assertFalse(product.image.storage.exists(old_image_name))
        self.assertTrue(product.image.storage.exists(product.image.name))
        replacement_path = urlsplit(replaced_image.data["image"]).path
        self.assertIn("/media/products/", replacement_path)
        with product.image.open("rb") as replacement_file:
            self.assertTrue(replacement_file.read())

        deactivated = self.admin_client.patch(
            f"/api/products/{product_id}/",
            {"status": Product.Status.INACTIVE},
            format="json",
        )
        self.assertEqual(deactivated.status_code, 200)
        self.assertEqual(deactivated.data["status"], Product.Status.INACTIVE)
        self.assertEqual(
            self.staff_client.get("/api/products/?status=active").data["count"],
            0,
        )

        category_delete = self.admin_client.delete(f"/api/categories/{category.pk}/")
        self.assertEqual(category_delete.status_code, 400)
        self.assertEqual(Category.objects.filter(pk=category.pk).count(), 1)

        deleted = self.admin_client.delete(f"/api/products/{product_id}/")
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(Product.objects.filter(pk=product_id).exists())
        self.assertFalse(Inventory.objects.filter(product_id=product_id).exists())

    def test_catalog_api_requires_supplier_authentication(self):
        self.assertIn(self.client.get("/api/products/").status_code, (401, 403))
        self.assertIn(self.client.get("/api/categories/").status_code, (401, 403))

    def test_only_supplier_admin_can_write_products_while_staff_can_read(self):
        category = self.create_category()
        product = self.create_product(category)

        self.assertEqual(self.staff_client.get("/api/products/").status_code, 200)
        self.assertEqual(
            self.staff_client.get(f"/api/products/{product.pk}/").status_code,
            200,
        )
        self.assertEqual(
            self.staff_client.post(
                "/api/products/",
                {
                    "name": "Staff-created product",
                    "sku": "STAFF-CREATE",
                    "category": category.pk,
                    "wholesale_price": "10.00",
                    "minimum_order_quantity": 1,
                },
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.staff_client.patch(
                f"/api/products/{product.pk}/",
                {"is_published": True},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.staff_client.delete(f"/api/products/{product.pk}/").status_code,
            403,
        )
        product.refresh_from_db()
        self.assertFalse(product.is_published)

    def test_public_catalog_only_exposes_published_active_products_and_categories(self):
        public_category = self.create_category("Public supplies")
        inactive_category = self.create_category("Private supplies", is_active=False)
        published = self.create_product(
            public_category,
            name="Published paper",
            sku="PUBLISHED-PAPER",
            is_published=True,
        )
        draft = self.create_product(public_category, name="Draft paper", sku="DRAFT-PAPER")
        inactive_product = self.create_product(
            public_category,
            name="Inactive paper",
            sku="INACTIVE-PAPER",
            status=Product.Status.INACTIVE,
            is_published=True,
        )
        hidden_by_category = self.create_product(
            inactive_category,
            name="Hidden category paper",
            sku="HIDDEN-CATEGORY-PAPER",
            is_published=True,
        )
        inventory = Inventory.objects.create(
            product=published,
            physical_stock=10,
            reserved_stock=9,
        )
        inventory_snapshot = (inventory.physical_stock, inventory.reserved_stock)

        categories = self.client.get("/api/store/categories/")
        self.assertEqual(categories.status_code, 200)
        category_names = {category["name"] for category in categories.data}
        self.assertIn(public_category.name, category_names)
        self.assertNotIn(inactive_category.name, category_names)

        products = self.client.get("/api/store/products/?search=paper")
        self.assertEqual(products.status_code, 200)
        self.assertEqual(
            [row["id"] for row in products.data["results"]],
            [published.pk],
        )
        self.assertTrue(products.data["results"][0]["is_available"])
        self.assertNotIn("available_stock", products.data["results"][0])
        self.assertEqual(
            self.client.get(f"/api/store/products/{published.pk}/").status_code,
            200,
        )
        inventory.refresh_from_db()
        self.assertEqual(
            (inventory.physical_stock, inventory.reserved_stock),
            inventory_snapshot,
        )
        inventory.reserved_stock = 10
        inventory.save(update_fields=["reserved_stock", "updated_at"])
        unavailable = self.client.get(f"/api/store/products/{published.pk}/")
        self.assertFalse(unavailable.data["is_available"])
        self.assertNotIn("available_stock", unavailable.data)
        self.assertEqual(
            self.client.post("/api/store/products/", {}, format="json").status_code,
            405,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/store/products/{published.pk}/",
                {"name": "Modified by visitor"},
                format="json",
            ).status_code,
            405,
        )
        self.assertNotIn("available_stock", products.data["results"][0])
        for hidden_product in (draft, inactive_product, hidden_by_category):
            self.assertEqual(
                self.client.get(f"/api/store/products/{hidden_product.pk}/").status_code,
                404,
            )
        publication = self.admin_client.patch(
            f"/api/products/{draft.pk}/",
            {"is_published": True},
            format="json",
        )
        self.assertEqual(publication.status_code, 200)
        self.assertEqual(
            self.client.get(f"/api/store/products/{draft.pk}/").status_code,
            200,
        )

    def test_public_catalog_supports_category_filter_and_rejects_invalid_category(self):
        category = self.create_category()
        product = self.create_product(category, is_published=True)

        filtered = self.client.get(f"/api/store/products/?category={category.pk}")
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual([row["id"] for row in filtered.data["results"]], [product.pk])

        invalid = self.client.get("/api/store/products/?category=invalid")
        self.assertEqual(invalid.status_code, 400)

    def test_public_catalog_returns_absolute_configured_image_urls_for_all_eight_products(self):
        category = self.create_category()
        products = [
            self.create_product(
                category,
                name=f"Published product {index}",
                sku=f"PUBLISHED-{index}",
                image=f"media/products/product-{index}.jpg",
                is_published=True,
            )
            for index in range(8)
        ]
        cloudinary_url = "https://res.cloudinary.com/example/image/upload"

        with patch(
            "core.catalog_serializers.ProductImageStorage.url",
            side_effect=lambda image_name: f"{cloudinary_url}/{image_name}",
        ):
            response = self.client.get("/api/store/products/?page_size=100")
            detail = self.client.get(f"/api/store/products/{products[0].pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 8)
        self.assertTrue(
            all(
                product["image"].startswith(f"{cloudinary_url}/")
                for product in response.data["results"]
            )
        )
        self.assertEqual(
            detail.data["image"],
            f"{cloudinary_url}/{products[0].image.name}",
        )

    def test_empty_product_catalog_includes_active_default_categories(self):
        products = self.admin_client.get("/api/products/")
        categories = self.admin_client.get("/api/categories/")

        self.assertEqual(products.status_code, 200)
        self.assertEqual(products.data["count"], 0)
        self.assertEqual(products.data["results"], [])
        self.assertEqual(categories.status_code, 200)
        self.assertEqual(categories.data["count"], len(DEFAULT_CATEGORY_NAMES))
        self.assertEqual(
            {category["name"] for category in categories.data["results"]},
            DEFAULT_CATEGORY_NAMES,
        )
        self.assertTrue(all(category["is_active"] for category in categories.data["results"]))

    def test_product_image_api_rejects_invalid_and_oversized_uploads(self):
        category = self.create_category()
        product_data = {
            "name": "Upload Validation Product",
            "sku": "UPLOAD-VALIDATION",
            "category": str(category.pk),
            "wholesale_price": "8.00",
            "minimum_order_quantity": "1",
        }
        invalid_image = SimpleUploadedFile(
            "not-an-image.png",
            b"not an image",
            content_type="image/png",
        )
        invalid_response = self.admin_client.post(
            "/api/products/",
            {**product_data, "image": invalid_image},
            format="multipart",
        )
        self.assertEqual(invalid_response.status_code, 400)

        oversized_image = SimpleUploadedFile(
            "oversized.png",
            b"x" * (5 * 1024 * 1024 + 1),
            content_type="image/png",
        )
        oversized_response = self.admin_client.post(
            "/api/products/",
            {**product_data, "image": oversized_image},
            format="multipart",
        )
        self.assertEqual(oversized_response.status_code, 400)
        self.assertIn("5 MB or smaller", str(oversized_response.data))
        self.assertEqual(Product.objects.count(), 0)
