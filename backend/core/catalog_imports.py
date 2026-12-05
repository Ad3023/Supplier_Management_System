import csv
import io
import json
import re
from collections import Counter
from zipfile import BadZipFile

from rest_framework.exceptions import ValidationError

from .catalog_serializers import ProductSerializer
from .models import Category

MAX_IMPORT_FILE_SIZE = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 200
MAX_IMPORT_IMAGE_BYTES = 25 * 1024 * 1024
PRODUCT_IMPORT_HEADERS = (
    "Product Name",
    "SKU",
    "Category",
    "Wholesale Price (ETB)",
    "MOQ",
    "Initial Physical Stock",
    "Description",
    "Product Image",
)

HEADER_FIELDS = {
    "productname": "name",
    "sku": "sku",
    "category": "category_name",
    "wholesalepriceetb": "wholesale_price",
    "moq": "minimum_order_quantity",
    "initialphysicalstock": "initial_stock",
    "description": "description",
    "productimage": "image_filename",
}


def _text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _header_key(value):
    return re.sub(r"[^a-z0-9]", "", _text(value).casefold())


def _column_indexes(header):
    indexes = {}
    for index, value in enumerate(header):
        key = _header_key(value)
        field = HEADER_FIELDS.get(key)
        if field:
            if field in indexes:
                raise ValidationError({"file": f"Duplicate column: {_text(value)}."})
            indexes[field] = index
    present_headers = {_header_key(value) for value in header}
    missing = [
        label
        for label in PRODUCT_IMPORT_HEADERS
        if _header_key(label) not in present_headers
    ]
    if missing:
        raise ValidationError(
            {"file": f"Missing required columns: {', '.join(missing)}."}
        )
    return indexes


def _rows_from_grid(grid):
    try:
        header = next(grid)
    except StopIteration:
        raise ValidationError({"file": "The import file is empty."})
    indexes = _column_indexes(header)
    rows = []
    for row_number, values in enumerate(grid, start=2):
        values = list(values)
        item = {
            field: _text(values[index]) if index < len(values) else ""
            for field, index in indexes.items()
        }
        if any(item.values()):
            item["row_number"] = row_number
            rows.append(item)
            if len(rows) > MAX_IMPORT_ROWS:
                raise ValidationError(
                    {"file": f"Import no more than {MAX_IMPORT_ROWS} product rows at once."}
                )
    if not rows:
        raise ValidationError({"file": "The import file has no product rows."})
    return rows


def parse_product_import_file(upload):
    if upload.size > MAX_IMPORT_FILE_SIZE:
        raise ValidationError({"file": "The spreadsheet must be 5 MB or smaller."})
    suffix = upload.name.rsplit(".", 1)[-1].casefold() if "." in upload.name else ""
    upload.seek(0)
    if suffix == "csv":
        try:
            content = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValidationError({"file": "CSV files must use UTF-8 encoding."})
        try:
            return _rows_from_grid(csv.reader(io.StringIO(content)))
        except csv.Error:
            raise ValidationError({"file": "The CSV file could not be parsed."})
    if suffix != "xlsx":
        raise ValidationError({"file": "Choose an .xlsx or .csv file."})

    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        workbook = load_workbook(upload, read_only=True, data_only=True)
        worksheet = workbook.active
        try:
            return _rows_from_grid(worksheet.iter_rows(values_only=True))
        finally:
            workbook.close()
    except (BadZipFile, InvalidFileException, KeyError, OSError, ValueError):
        raise ValidationError({"file": "The .xlsx file could not be read."})


def parse_rows_payload(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            raise ValidationError({"rows": "Rows must be valid JSON."})
    if not isinstance(value, list) or not value:
        raise ValidationError({"rows": "Provide at least one product row."})
    if len(value) > MAX_IMPORT_ROWS:
        raise ValidationError(
            {"rows": f"Import no more than {MAX_IMPORT_ROWS} product rows at once."}
        )
    if not all(isinstance(row, dict) for row in value):
        raise ValidationError({"rows": "Each product row must be an object."})
    return value


def _serializer_errors(errors):
    return {
        field: [str(message) for message in messages]
        for field, messages in errors.items()
    }


def validate_product_import_rows(rows, request):
    categories = list(Category.objects.filter(is_active=True))
    categories_by_id = {category.pk: category for category in categories}
    categories_by_name = {category.name.strip().casefold(): category for category in categories}
    sku_counts = Counter(
        _text(row.get("sku")).casefold()
        for row in rows
        if _text(row.get("sku"))
    )
    validated_rows = []

    for index, row in enumerate(rows, start=1):
        row_number = row.get("row_number", index + 1)
        try:
            row_number = int(row_number)
        except (TypeError, ValueError):
            row_number = index + 1

        category_value = row.get("category") or row.get("category_name") or ""
        category_text = _text(row.get("category_name") or category_value)
        category = None
        if isinstance(category_value, int) or _text(category_value).isdigit():
            try:
                category = categories_by_id.get(int(category_value))
            except (TypeError, ValueError):
                category = None
        if category is None:
            category = categories_by_name.get(_text(category_value).casefold())

        initial_stock = row.get("initial_stock")
        if initial_stock is None or _text(initial_stock) == "":
            initial_stock = 0
        data = {
            "name": _text(row.get("name")),
            "sku": _text(row.get("sku")),
            "category": category.pk if category else category_value,
            "description": _text(row.get("description")),
            "wholesale_price": _text(row.get("wholesale_price")),
            "minimum_order_quantity": _text(row.get("minimum_order_quantity")),
            "initial_stock": _text(initial_stock),
        }
        if row.get("image") is not None:
            data["image"] = row["image"]

        serializer = ProductSerializer(data=data, context={"request": request})
        serializer.is_valid()
        errors = _serializer_errors(serializer.errors)
        if not category:
            errors["category"] = ["Choose an active category that already exists."]
        sku_key = data["sku"].casefold()
        if sku_key and sku_counts[sku_key] > 1:
            errors["sku"] = ["This SKU appears more than once in the import."]

        validated_rows.append(
            {
                "row_number": row_number,
                "client_id": _text(row.get("client_id")) or str(row_number),
                "name": data["name"],
                "sku": data["sku"],
                "category": str(category.pk) if category else "",
                "category_name": category.name if category else category_text,
                "wholesale_price": data["wholesale_price"],
                "minimum_order_quantity": data["minimum_order_quantity"],
                "initial_stock": data["initial_stock"],
                "description": data["description"],
                "image_filename": _text(row.get("image_filename")),
                "errors": errors,
                "is_valid": not errors,
                "_serializer": serializer,
            }
        )
    return validated_rows


def public_import_row(row):
    return {key: value for key, value in row.items() if key != "_serializer"}
