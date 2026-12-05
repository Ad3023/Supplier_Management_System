from io import BytesIO

from django.db import IntegrityError, transaction
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.defined_name import DefinedName
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .catalog_imports import (
    MAX_IMPORT_IMAGE_BYTES,
    PRODUCT_IMPORT_HEADERS,
    parse_product_import_file,
    parse_rows_payload,
    public_import_row,
    validate_product_import_rows,
)
from .models import Category, Product
from .permissions import IsSupplierAdmin, IsSupplierMember

EXAMPLE_NAMES = {
    "computers & laptops": "Example: business laptop",
    "computer accessories": "Example: wireless keyboard",
    "printers & scanners": "Example: office laser printer",
    "mobile phones & tablets": "Example: business tablet",
    "networking equipment": "Example: gigabit network switch",
    "office electronics": "Example: presentation projector",
    "office furniture": "Example: adjustable office desk",
    "stationery & office supplies": "Example: A4 paper carton",
    "electrical equipment": "Example: commercial circuit breaker",
    "home appliances": "Example: energy-efficient refrigerator",
    "industrial equipment": "Example: industrial air compressor",
    "construction materials": "Example: cement bags",
    "safety equipment": "Example: industrial safety helmet",
    "cleaning supplies": "Example: commercial floor cleaner",
    "packaging materials": "Example: corrugated carton box",
    "hardware & tools": "Example: professional drill set",
    "clothing & uniforms": "Example: workwear uniform set",
    "food & beverages": "Example: bottled drinking water",
}


def build_product_import_template(categories):
    workbook = Workbook()
    products = workbook.active
    products.title = "Products"
    products.append(PRODUCT_IMPORT_HEADERS)
    for category in categories:
        example = EXAMPLE_NAMES.get(
            category.name.casefold(),
            f"Example: {category.name[:220]} item",
        )
        products.append(
            [example, "", category.name, "", "", 0, "", ""]
        )
    products.freeze_panes = "A2"
    products.auto_filter.ref = f"A1:H{max(products.max_row, 1)}"
    widths = [34, 20, 32, 24, 12, 24, 44, 28]
    for column, width in enumerate(widths, start=1):
        products.column_dimensions[chr(64 + column)].width = width
    for cell in products[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F2354")
        cell.alignment = Alignment(wrap_text=True)
    for cell in products["A"][1:]:
        cell.font = Font(italic=True, color="666666")

    instructions = workbook.create_sheet("Instructions")
    instructions.append(["Bulk Product Import"])
    instructions.append(["Replace or remove every example row before importing."])
    instructions.append(["Product Name, SKU, Category, Wholesale Price, and MOQ are required."])
    instructions.append(["Initial Physical Stock may be blank (it defaults to 0)."])
    instructions.append(["Choose a separate image for each row in the preview."])
    instructions.append(["Imported products stay inactive until reviewed and activated."])
    instructions.column_dimensions["A"].width = 95
    instructions["A1"].font = Font(bold=True, size=16, color="0F2354")
    for row in instructions.iter_rows(min_row=2):
        row[0].alignment = Alignment(wrap_text=True)

    category_options = workbook.create_sheet("Category Options")
    category_options.sheet_state = "hidden"
    category_options.append(["Active Categories"])
    for category in categories:
        category_options.append([category.name])
    if categories:
        workbook.defined_names.add(
            DefinedName(
                "ProductCategoryNames",
                attr_text=f"'Category Options'!$A$2:$A${len(categories) + 1}",
            )
        )
        category_validation = DataValidation(
            type="list",
            formula1="=ProductCategoryNames",
            allow_blank=False,
        )
        products.add_data_validation(category_validation)
        category_validation.add(f"C2:C{max(products.max_row, 200)}")
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


class ProductImportTemplateView(APIView):
    permission_classes = [IsSupplierMember]

    def get(self, request):
        categories = list(Category.objects.filter(is_active=True).order_by("name"))
        content = build_product_import_template(categories)
        response = HttpResponse(
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="product-import-template.xlsx"'
        return response


class ProductImportPreviewView(APIView):
    permission_classes = [IsSupplierMember]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def post(self, request):
        if "file" in request.FILES:
            rows = parse_product_import_file(request.FILES["file"])
        elif "rows" in request.data:
            rows = parse_rows_payload(request.data["rows"])
        else:
            return Response(
                {"file": ["Upload a spreadsheet or provide edited preview rows."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        prepared = validate_product_import_rows(rows, request)
        public_rows = [public_import_row(row) for row in prepared]
        valid_count = sum(row["is_valid"] for row in public_rows)
        return Response(
            {
                "rows": public_rows,
                "valid_count": valid_count,
                "invalid_count": len(public_rows) - valid_count,
            }
        )


class ProductBulkImportView(APIView):
    permission_classes = [IsSupplierAdmin]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def post(self, request):
        if "rows" not in request.data:
            return Response(
                {"rows": ["Provide the reviewed product rows to import."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        rows = parse_rows_payload(request.data["rows"])
        image_files = list(request.FILES.values())
        if sum(image.size for image in image_files) > MAX_IMPORT_IMAGE_BYTES:
            return Response(
                {"images": ["Combined product images must be 25 MB or smaller."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        for index, row in enumerate(rows):
            image = request.FILES.get(f"image_{index}")
            if image:
                row["image"] = image

        prepared = validate_product_import_rows(rows, request)
        imported = []
        failed_rows = []
        for row in prepared:
            public_row = public_import_row(row)
            if not row["is_valid"]:
                failed_rows.append(
                    {
                        "row_number": row["row_number"],
                        "client_id": row["client_id"],
                        "sku": row["sku"],
                        "errors": row["errors"],
                    }
                )
                continue
            try:
                with transaction.atomic():
                    product = row["_serializer"].save(status=Product.Status.INACTIVE)
            except IntegrityError:
                failed_rows.append(
                    {
                        "row_number": row["row_number"],
                        "client_id": row["client_id"],
                        "sku": row["sku"],
                        "errors": {
                            "sku": [
                                "A database constraint prevented this row; review the SKU and values."
                            ]
                        },
                    }
                )
                continue
            imported.append(
                {
                    "row_number": public_row["row_number"],
                    "client_id": public_row["client_id"],
                    "product_id": product.pk,
                    "sku": product.sku,
                    "status": product.status,
                }
            )

        return Response(
            {
                "imported": imported,
                "failed_rows": failed_rows,
                "imported_count": len(imported),
                "failed_count": len(failed_rows),
            }
        )
