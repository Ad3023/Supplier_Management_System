import core.storage
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0011_supplierinvitation"),
    ]

    operations = [
        migrations.AlterField(
            model_name="product",
            name="image",
            field=models.ImageField(
                blank=True,
                null=True,
                storage=core.storage.ProductImageStorage(),
                upload_to="products/",
            ),
        ),
    ]
