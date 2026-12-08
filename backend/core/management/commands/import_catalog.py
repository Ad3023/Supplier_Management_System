import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, connections, transaction
from django.db.utils import OperationalError
from cloudinary.exceptions import Error as CloudinaryError

from core.models import Category, Inventory, Product


FORMAT_VERSION = 1
CHUNK_SIZE = 1024 * 1024
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class Command(BaseCommand):
    help = "Preflight or safely import a catalog manifest and its product images."

    def add_arguments(self, parser):
        parser.add_argument("--input", required=True, help="Path to an export_catalog JSON file.")
        parser.add_argument("--images-dir", required=True, help="Directory containing exported images.")
        parser.add_argument(
            "--database",
            default=DEFAULT_DB_ALIAS,
            help="Django database alias to inspect or import (default: default).",
        )
        parser.add_argument("--expected-db-host", required=True, help="Expected database hostname.")
        parser.add_argument("--expected-db-name", required=True, help="Expected database name.")
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument("--dry-run", action="store_true", help="Validate without changing data.")
        mode.add_argument("--apply", action="store_true", help="Apply after all checks pass.")
        parser.add_argument(
            "--confirm-production",
            action="store_true",
            help="Required with --apply; confirms the verified Neon production target.",
        )

    def handle(self, *args, **options):
        database = options["database"]
        connection = connections[database]
        _verify_database_target(
            connection,
            options["expected_db_host"],
            options["expected_db_name"],
            require_neon=True,
        )
        if options["apply"] and not options["confirm_production"]:
            raise CommandError("--apply requires --confirm-production.")
        if not settings.CLOUDINARY_URL:
            raise CommandError("CLOUDINARY_URL is not configured; no records were changed.")
        image_storage = Product._meta.get_field("image").storage
        from cloudinary_storage.storage import MediaCloudinaryStorage

        if not isinstance(image_storage, MediaCloudinaryStorage):
            raise CommandError(
                "Product image storage is not Cloudinary; no records were changed."
            )

        manifest_path = Path(options["input"]).expanduser().resolve()
        image_root = Path(options["images_dir"]).expanduser().resolve()
        manifest = _read_manifest(manifest_path)
        categories, products = _validate_manifest(manifest, image_root)

        alias = database
        category_map, new_categories = _check_categories(categories, alias)
        new_products, unchanged_count = _check_products(
            products,
            category_map,
            alias,
        )
        self.stdout.write(
            f"Target verified: {connection.settings_dict['HOST']} / "
            f"{connection.settings_dict['NAME']}."
        )
        self.stdout.write(
            f"Preflight passed: {len(new_categories)} new categories, "
            f"{len(new_products)} new products, {unchanged_count} exact existing products."
        )

        if options["dry_run"]:
            self.stdout.write(self.style.SUCCESS("Dry run complete; no records or images changed."))
            return

        uploaded_names = {}
        try:
            for product in new_products:
                image = product["image"]
                if image and image["path"] not in uploaded_names:
                    source_path = image_root.joinpath(*PurePosixPath(image["path"]).parts)
                    try:
                        with source_path.open("rb") as source:
                            stored_name = image_storage.save(
                                image["path"],
                                File(source, name=PurePosixPath(image["path"]).name),
                            )
                    except (CloudinaryError, OSError):
                        raise CommandError(
                            "Cloudinary image upload failed; database records were not changed. "
                            "Provider details are suppressed to protect credentials."
                        ) from None
                    uploaded_names[image["path"]] = stored_name

            with transaction.atomic(using=alias):
                categories_by_name = {
                    category.name.casefold(): category
                    for category in Category.objects.using(alias).all()
                }
                for category_data in new_categories:
                    category = Category.objects.using(alias).create(**category_data)
                    categories_by_name[category.name.casefold()] = category

                for product_data in new_products:
                    category = categories_by_name[product_data["category"].casefold()]
                    values = {
                        key: product_data[key]
                        for key in (
                            "name",
                            "sku",
                            "description",
                            "wholesale_price",
                            "minimum_order_quantity",
                            "status",
                            "is_published",
                        )
                    }
                    product = Product(
                        category=category,
                        **values,
                    )
                    image = product_data["image"]
                    if image:
                        product.image.name = uploaded_names[image["path"]]
                    product.save(using=alias)

                    inventory = product_data["inventory"]
                    if inventory is not None:
                        Inventory.objects.using(alias).create(product=product, **inventory)
        except (DatabaseError, OSError, CloudinaryError, CommandError):
            _cleanup_uploaded_images(image_storage, uploaded_names.values())
            raise

        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {len(new_categories)} categories and {len(new_products)} products."
            )
        )


def _verify_database_target(connection, expected_host, expected_name, require_neon):
    host = connection.settings_dict.get("HOST", "").strip().lower()
    name = connection.settings_dict.get("NAME", "")
    expected_host = expected_host.strip().lower()
    expected_name = expected_name.strip()
    if not expected_host or not expected_name:
        raise CommandError("Expected database host and name must not be empty.")
    if connection.vendor != "postgresql":
        raise CommandError("The configured target is not PostgreSQL; no records were changed.")
    if host != expected_host or name != expected_name:
        raise CommandError(
            "Configured database does not match the expected host and name; no records were changed."
        )
    if require_neon and not host.endswith(".neon.tech"):
        raise CommandError(
            "Apply mode requires the verified Neon PostgreSQL hostname; no records were changed."
        )
    try:
        connection.ensure_connection()
    except OperationalError:
        raise CommandError(
            "Could not connect to the configured database; credentials and connection details "
            "are suppressed."
        ) from None


def _read_manifest(path):
    try:
        with path.open(encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)
    except (OSError, json.JSONDecodeError):
        raise CommandError("Could not read a valid catalog manifest.") from None
    if not isinstance(manifest, dict) or manifest.get("format_version") != FORMAT_VERSION:
        raise CommandError("Unsupported or invalid catalog manifest format.")
    return manifest


def _validate_manifest(manifest, image_root):
    if set(manifest) != {"format_version", "categories", "products"}:
        raise CommandError("Catalog manifest contains missing or unexpected fields.")
    categories = manifest["categories"]
    products = manifest["products"]
    if not isinstance(categories, list) or not isinstance(products, list):
        raise CommandError("Catalog categories and products must be JSON arrays.")

    category_names = set()
    validated_categories = []
    for category in categories:
        _require_keys(category, {"name", "description", "is_active"})
        name = _required_string(category["name"], "category name", allow_empty=False)
        folded_name = name.casefold()
        if folded_name in category_names:
            raise CommandError(f"Duplicate category name in manifest: {name!r}.")
        category_names.add(folded_name)
        if not isinstance(category["is_active"], bool):
            raise CommandError(f"Category {name!r} has an invalid active flag.")
        validated_categories.append(
            {
                "name": _clean_field(Category, "name", name, "category name"),
                "description": _clean_field(
                    Category,
                    "description",
                    _required_string(category["description"], "category description"),
                    "category description",
                ),
                "is_active": category["is_active"],
            }
        )

    product_skus = set()
    image_hashes = {}
    validated_products = []
    for product in products:
        _require_keys(
            product,
            {
                "name",
                "sku",
                "category",
                "description",
                "wholesale_price",
                "minimum_order_quantity",
                "status",
                "is_published",
                "image",
                "inventory",
            },
        )
        name = _clean_field(
            Product,
            "name",
            _required_string(product["name"], "product name", allow_empty=False),
            "product name",
        )
        sku = _clean_field(
            Product,
            "sku",
            _required_string(product["sku"], "product SKU", allow_empty=False),
            "product SKU",
        )
        folded_sku = sku.casefold()
        if folded_sku in product_skus:
            raise CommandError(f"Duplicate product SKU in manifest: {sku!r}.")
        product_skus.add(folded_sku)

        category = _required_string(
            product["category"],
            "product category",
            allow_empty=False,
        )
        if category.casefold() not in category_names:
            raise CommandError(f"Product {sku!r} refers to a missing category.")
        if not isinstance(product["is_published"], bool):
            raise CommandError(f"Product {sku!r} has an invalid publication flag.")
        if not isinstance(product["wholesale_price"], str):
            raise CommandError(f"Product {sku!r} has an invalid wholesale price.")
        try:
            price = Decimal(product["wholesale_price"])
        except (InvalidOperation, TypeError):
            raise CommandError(f"Product {sku!r} has an invalid wholesale price.") from None
        if not price.is_finite() or price < 0:
            raise CommandError(f"Product {sku!r} has an invalid wholesale price.")
        price = _clean_field(Product, "wholesale_price", price, f"price for SKU {sku!r}")
        minimum_order_quantity = _clean_field(
            Product,
            "minimum_order_quantity",
            _nonnegative_integer(
                product["minimum_order_quantity"],
                f"minimum order quantity for SKU {sku!r}",
                minimum=1,
            ),
            f"minimum order quantity for SKU {sku!r}",
        )
        status = product["status"]
        if not isinstance(status, str) or status not in Product.Status.values:
            raise CommandError(f"Product {sku!r} has an invalid status.")
        status = _clean_field(Product, "status", status, f"status for SKU {sku!r}")

        image = product["image"]
        if image is not None:
            _require_keys(image, {"path", "sha256"})
            image_path = _safe_image_path(image["path"])
            checksum = image["sha256"]
            if not isinstance(checksum, str) or not SHA256_PATTERN.fullmatch(checksum):
                raise CommandError(f"Product {sku!r} has an invalid image checksum.")
            previous_checksum = image_hashes.setdefault(image_path.as_posix(), checksum)
            if previous_checksum != checksum:
                raise CommandError("The manifest assigns conflicting checksums to an image path.")
            _verify_image(image_root, image_path, checksum, sku)
            image = {"path": image_path.as_posix(), "sha256": checksum}

        inventory = product["inventory"]
        if inventory is not None:
            _require_keys(inventory, {"physical_stock", "reserved_stock", "minimum_stock_level"})
            inventory = {
                key: _clean_field(
                    Inventory,
                    key,
                    _nonnegative_integer(value, f"{key} for SKU {sku!r}"),
                    f"{key} for SKU {sku!r}",
                )
                for key, value in inventory.items()
            }
            if inventory["reserved_stock"] > inventory["physical_stock"]:
                raise CommandError(f"Reserved stock exceeds physical stock for SKU {sku!r}.")

        validated_products.append(
            {
                "name": name,
                "sku": sku,
                "category": category,
                "description": _clean_field(
                    Product,
                    "description",
                    _required_string(product["description"], "product description"),
                    f"description for SKU {sku!r}",
                ),
                "wholesale_price": price,
                "minimum_order_quantity": minimum_order_quantity,
                "status": status,
                "is_published": product["is_published"],
                "image": image,
                "inventory": inventory,
            }
        )
    return validated_categories, validated_products


def _check_categories(categories, alias):
    category_map = {}
    new_categories = []
    existing_categories = list(Category.objects.using(alias).all())
    existing_by_name = {}
    for category in existing_categories:
        existing_by_name.setdefault(category.name.casefold(), []).append(category)

    for category_data in categories:
        name = category_data["name"]
        matches = existing_by_name.get(name.casefold(), [])
        if len(matches) > 1:
            raise CommandError(f"Multiple existing categories match {name!r}; no changes made.")
        if not matches:
            new_categories.append(category_data)
            continue
        existing = matches[0]
        if (
            existing.name != category_data["name"]
            or existing.description != category_data["description"]
            or existing.is_active != category_data["is_active"]
        ):
            raise CommandError(
                f"Existing category {name!r} differs from the export; no records were changed."
            )
        category_map[name.casefold()] = existing
    return category_map, new_categories


def _check_products(products, category_map, alias):
    new_products = []
    unchanged_count = 0
    for product_data in products:
        existing = Product.objects.using(alias).filter(sku__iexact=product_data["sku"]).first()
        if existing is None:
            new_products.append(product_data)
            continue
        category = category_map.get(product_data["category"].casefold())
        if category is None:
            category = Category.objects.using(alias).filter(
                name__iexact=product_data["category"]
            ).first()
        if category is None or not _product_matches(existing, product_data, category, alias):
            raise CommandError(
                f"Existing SKU {product_data['sku']!r} conflicts with the export; "
                "no records were changed."
            )
        unchanged_count += 1
    return new_products, unchanged_count


def _product_matches(existing, expected, category, alias):
    if any(
        getattr(existing, field) != expected[field]
        for field in (
            "name",
            "sku",
            "description",
            "wholesale_price",
            "minimum_order_quantity",
            "status",
            "is_published",
        )
    ):
        return False
    if existing.category_id != category.pk:
        return False

    expected_image = expected["image"]
    if bool(existing.image) != (expected_image is not None):
        return False
    if expected_image is not None:
        try:
            with existing.image.storage.open(existing.image.name, "rb") as image_file:
                if _hash_stream(image_file) != expected_image["sha256"]:
                    return False
        except (OSError, CloudinaryError):
            return False

    expected_inventory = expected["inventory"]
    existing_inventory = Inventory.objects.using(alias).filter(product_id=existing.pk).first()
    if (existing_inventory is None) != (expected_inventory is None):
        return False
    if existing_inventory is not None and any(
        getattr(existing_inventory, field) != value
        for field, value in expected_inventory.items()
    ):
        return False
    return True


def _verify_image(image_root, image_path, expected_checksum, sku):
    source_path = image_root.joinpath(*image_path.parts).resolve()
    root = image_root.resolve()
    if not source_path.is_relative_to(root) or not source_path.is_file():
        raise CommandError(f"Image file for SKU {sku!r} is missing or unsafe.")
    try:
        with source_path.open("rb") as image_file:
            actual_checksum = _hash_stream(image_file)
    except OSError:
        raise CommandError(f"Could not read image file for SKU {sku!r}.") from None
    if actual_checksum != expected_checksum:
        raise CommandError(f"Image checksum mismatch for SKU {sku!r}; no records were changed.")


def _hash_stream(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(CHUNK_SIZE):
        digest.update(chunk)
    return digest.hexdigest()


def _safe_image_path(value):
    if not isinstance(value, str):
        raise CommandError("An image path in the manifest is invalid.")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or len(path.parts) < 2
        or path.parts[0] != "products"
        or any(part in {"", ".", ".."} for part in path.parts)
        or "\\" in value
    ):
        raise CommandError("An image path in the manifest is unsafe.")
    return path


def _cleanup_uploaded_images(storage, names):
    failures = 0
    for name in set(names):
        try:
            storage.delete(name)
        except (CloudinaryError, OSError):
            failures += 1
    if failures:
        raise CommandError(
            "Import failed and uploaded-image cleanup was incomplete; "
            "review the media provider for orphaned files."
        )


def _require_keys(value, expected):
    if not isinstance(value, dict) or set(value) != expected:
        raise CommandError("Catalog manifest contains a malformed record.")


def _required_string(value, field_name, allow_empty=True):
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise CommandError(f"Invalid {field_name} in catalog manifest.")
    return value


def _clean_field(model, field_name, value, label):
    try:
        return model._meta.get_field(field_name).clean(value, None)
    except ValidationError:
        raise CommandError(f"Invalid {label} in catalog manifest.") from None


def _nonnegative_integer(value, field_name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise CommandError(f"Invalid {field_name} in catalog manifest.")
    return value
