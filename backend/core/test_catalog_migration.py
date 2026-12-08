import hashlib
import tempfile
from pathlib import Path
from types import SimpleNamespace

from django.core.management.base import CommandError
from django.test import SimpleTestCase

from .management.commands.import_catalog import (
    _safe_image_path,
    _validate_manifest,
    _verify_database_target,
)


class CatalogMigrationValidationTests(SimpleTestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.image_root = Path(self.temporary_directory.name)
        image_directory = self.image_root / "products"
        image_directory.mkdir()
        self.image_bytes = b"original product image"
        (image_directory / "item.jpg").write_bytes(self.image_bytes)
        self.checksum = hashlib.sha256(self.image_bytes).hexdigest()

    def manifest(self, image_checksum=None):
        return {
            "format_version": 1,
            "categories": [
                {"name": "Office Supplies", "description": "", "is_active": True}
            ],
            "products": [
                {
                    "name": "Paper",
                    "sku": "PAPER-1",
                    "category": "Office Supplies",
                    "description": "Paper reams",
                    "wholesale_price": "10.00",
                    "minimum_order_quantity": 1,
                    "status": "active",
                    "is_published": True,
                    "image": {
                        "path": "products/item.jpg",
                        "sha256": image_checksum or self.checksum,
                    },
                    "inventory": {
                        "physical_stock": 5,
                        "reserved_stock": 2,
                        "minimum_stock_level": 1,
                    },
                }
            ],
        }

    def test_manifest_validation_accepts_verified_image_and_stock(self):
        categories, products = _validate_manifest(self.manifest(), self.image_root)

        self.assertEqual(categories[0]["name"], "Office Supplies")
        self.assertEqual(products[0]["inventory"]["physical_stock"], 5)
        self.assertEqual(products[0]["image"]["sha256"], self.checksum)

    def test_manifest_validation_rejects_modified_image(self):
        with self.assertRaisesMessage(CommandError, "Image checksum mismatch"):
            _validate_manifest(
                self.manifest("0" * 64),
                self.image_root,
            )

    def test_manifest_validation_rejects_duplicate_case_insensitive_skus(self):
        manifest = self.manifest()
        manifest["products"].append({**manifest["products"][0], "sku": "paper-1"})

        with self.assertRaisesMessage(CommandError, "Duplicate product SKU"):
            _validate_manifest(manifest, self.image_root)

    def test_image_path_rejects_traversal(self):
        with self.assertRaisesMessage(CommandError, "unsafe"):
            _safe_image_path("products/../../outside.jpg")

    def test_target_check_requires_exact_postgresql_host_and_database(self):
        connection = SimpleNamespace(
            settings_dict={"HOST": "ep-example.neon.tech", "NAME": "supplier"},
            vendor="postgresql",
            ensure_connection=lambda: None,
        )

        _verify_database_target(
            connection,
            "ep-example.neon.tech",
            "supplier",
            require_neon=True,
        )
        with self.assertRaisesMessage(CommandError, "does not match"):
            _verify_database_target(
                connection,
                "another.neon.tech",
                "supplier",
                require_neon=True,
            )
