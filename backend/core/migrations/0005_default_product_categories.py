from django.db import migrations


DEFAULT_CATEGORIES = (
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
)


def create_default_categories(apps, schema_editor):
    Category = apps.get_model("core", "Category")
    categories = Category.objects.using(schema_editor.connection.alias)
    existing_names = {
        name.strip().casefold()
        for name in categories.values_list("name", flat=True)
    }

    for name in DEFAULT_CATEGORIES:
        normalized_name = name.casefold()
        if normalized_name in existing_names:
            continue
        categories.create(name=name, is_active=True)
        existing_names.add(normalized_name)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_category_product_inventory_and_more"),
    ]

    operations = [
        migrations.RunPython(
            create_default_categories,
            migrations.RunPython.noop,
        ),
    ]
