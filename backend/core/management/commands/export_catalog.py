import hashlib
import json
from pathlib import Path, PurePosixPath

from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS

from core.models import Category, Inventory, Product


FORMAT_VERSION = 1
CHUNK_SIZE = 1024 * 1024


class Command(BaseCommand):
    help = "Export categories, products, inventory, and product image files."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True, help="Path for the catalog JSON manifest.")
        parser.add_argument("--images-dir", required=True, help="New directory for image copies.")
        parser.add_argument(
            "--database",
            default=DEFAULT_DB_ALIAS,
            help="Django database alias to export (default: default).",
        )

    def handle(self, *args, **options):
        output = Path(options["output"]).expanduser().resolve()
        images_dir = Path(options["images_dir"]).expanduser().resolve()
        database = options["database"]

        if output.exists():
            raise CommandError(f"Manifest already exists: {output}")
        if images_dir.exists():
            raise CommandError(f"Image directory already exists: {images_dir}")
        if not output.parent.is_dir():
            raise CommandError(f"Manifest parent directory does not exist: {output.parent}")

        categories = list(
            Category.objects.using(database)
            .order_by("name", "pk")
            .values("name", "description", "is_active")
        )
        category_names = {row["name"] for row in categories}
        products = []
        images_dir.mkdir(parents=True)

        try:
            for product in (
                Product.objects.using(database)
                .select_related("category")
                .prefetch_related("inventory")
                .order_by("sku", "pk")
            ):
                if product.category.name not in category_names:
                    raise CommandError(
                        f"Product {product.sku!r} refers to an unexported category."
                    )

                image = None
                if product.image:
                    image_path = _safe_image_path(product.image.name)
                    destination = images_dir.joinpath(*image_path.parts)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    image_hash = hashlib.sha256()
                    try:
                        with product.image.storage.open(product.image.name, "rb") as source:
                            with destination.open("xb") as target:
                                while chunk := source.read(CHUNK_SIZE):
                                    image_hash.update(chunk)
                                    target.write(chunk)
                    except (OSError, ValueError) as error:
                        raise CommandError(
                            f"Could not copy image for product SKU {product.sku!r}."
                        ) from error
                    image = {
                        "path": image_path.as_posix(),
                        "sha256": image_hash.hexdigest(),
                    }

                inventory = None
                if hasattr(product, "inventory"):
                    inventory = {
                        "physical_stock": product.inventory.physical_stock,
                        "reserved_stock": product.inventory.reserved_stock,
                        "minimum_stock_level": product.inventory.minimum_stock_level,
                    }

                products.append(
                    {
                        "name": product.name,
                        "sku": product.sku,
                        "category": product.category.name,
                        "description": product.description,
                        "wholesale_price": format(product.wholesale_price, "f"),
                        "minimum_order_quantity": product.minimum_order_quantity,
                        "status": product.status,
                        "is_published": product.is_published,
                        "image": image,
                        "inventory": inventory,
                    }
                )

            manifest = {
                "format_version": FORMAT_VERSION,
                "categories": categories,
                "products": products,
            }
            with output.open("x", encoding="utf-8", newline="\n") as manifest_file:
                json.dump(manifest, manifest_file, ensure_ascii=False, indent=2)
                manifest_file.write("\n")
        except Exception:
            _remove_empty_or_partial_export(images_dir)
            if output.exists():
                output.unlink()
            raise

        self.stdout.write(
            self.style.SUCCESS(
                f"Exported {len(categories)} categories and {len(products)} products "
                f"to {output}; image copies are in {images_dir}."
            )
        )


def _safe_image_path(value):
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or len(path.parts) < 2
        or path.parts[0] != "products"
        or any(part in {"", ".", ".."} for part in path.parts)
        or "\\" in value
    ):
        raise CommandError("A product image has an unsafe storage path.")
    return path


def _remove_empty_or_partial_export(path):
    if not path.exists():
        return
    for item in sorted(path.rglob("*"), reverse=True):
        if item.is_file():
            item.unlink()
        elif item.is_dir():
            item.rmdir()
    path.rmdir()
