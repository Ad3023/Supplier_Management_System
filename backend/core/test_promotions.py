from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from .models import Category, Product, Promotion
from .roles import SUPPLIER_ADMIN_ROLE, SUPPLIER_STAFF_ROLE

User = get_user_model()


class PublicPromotionApiTests(APITestCase):
    def setUp(self):
        admin_group, _ = Group.objects.get_or_create(name=SUPPLIER_ADMIN_ROLE)
        staff_group, _ = Group.objects.get_or_create(name=SUPPLIER_STAFF_ROLE)
        self.admin = User.objects.create_user(
            username="promotion-admin",
            password="Secure-Promotion-Admin!",
        )
        self.admin.groups.add(admin_group)
        self.staff = User.objects.create_user(
            username="promotion-staff",
            password="Secure-Promotion-Staff!",
        )
        self.staff.groups.add(staff_group)
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=self.staff)
        self.category = Category.objects.create(name="Promotion category")

    def create_product(self, *, category=None, **extra):
        values = {
            "name": "Wholesale product",
            "sku": "PROMOTION-PRODUCT",
            "category": category or self.category,
            "wholesale_price": "125.00",
            "minimum_order_quantity": 5,
            "is_published": True,
        }
        values.update(extra)
        return Product.objects.create(**values)

    def test_public_promotions_exclude_inactive_expired_and_hidden_products(self):
        product = self.create_product()
        draft = self.create_product(
            name="Unpublished product",
            sku="PROMOTION-DRAFT",
            is_published=False,
        )
        inactive = self.create_product(
            name="Inactive product",
            sku="PROMOTION-INACTIVE",
            status=Product.Status.INACTIVE,
        )
        hidden_category = Category.objects.create(
            name="Inactive promotion category",
            is_active=False,
        )
        hidden = self.create_product(
            name="Inactive category product",
            sku="PROMOTION-CATEGORY",
            category=hidden_category,
        )
        now = timezone.now()
        banner = Promotion.objects.create(title="Current banner", is_active=True)
        offer = Promotion.objects.create(
            title="Current product offer",
            offer_text="Supplier offer details",
            product=product,
            is_active=True,
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=1),
        )
        Promotion.objects.create(title="Disabled", is_active=False)
        Promotion.objects.create(
            title="Future",
            is_active=True,
            starts_at=now + timedelta(days=1),
        )
        Promotion.objects.create(
            title="Expired",
            is_active=True,
            ends_at=now - timedelta(seconds=1),
        )
        Promotion.objects.create(title="Draft offer", product=draft, is_active=True)
        Promotion.objects.create(title="Inactive offer", product=inactive, is_active=True)
        Promotion.objects.create(title="Hidden category offer", product=hidden, is_active=True)

        response = self.client.get("/api/store/promotions/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {promotion["id"] for promotion in response.data["results"]},
            {banner.pk, offer.pk},
        )
        offer_data = next(
            promotion for promotion in response.data["results"]
            if promotion["id"] == offer.pk
        )
        self.assertEqual(offer_data["product"]["id"], product.pk)
        self.assertEqual(offer_data["product"]["wholesale_price"], "125.00")
        self.assertEqual(
            self.client.post("/api/store/promotions/", {}, format="json").status_code,
            405,
        )

    def test_only_supplier_admin_can_manage_promotions(self):
        self.assertEqual(self.staff_client.get("/api/promotions/").status_code, 403)
        self.assertEqual(
            self.staff_client.post(
                "/api/promotions/",
                {"title": "Staff promotion", "is_active": True},
                format="json",
            ).status_code,
            403,
        )
        response = self.admin_client.post(
            "/api/promotions/",
            {
                "title": "Admin promotion",
                "offer_text": "Terms set by the supplier",
                "product": self.create_product().pk,
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        promotion = Promotion.objects.get(pk=response.data["id"])
        self.assertEqual(promotion.created_by, self.admin)

    def test_invalid_product_and_promotion_dates_are_rejected(self):
        draft = self.create_product(
            name="Draft product",
            sku="PROMOTION-DATE-DRAFT",
            is_published=False,
        )
        hidden_product = self.admin_client.post(
            "/api/promotions/",
            {"title": "Hidden offer", "product": draft.pk},
            format="json",
        )
        self.assertEqual(hidden_product.status_code, 400)
        self.assertIn("product", hidden_product.data)

        now = timezone.now()
        invalid_dates = self.admin_client.post(
            "/api/promotions/",
            {
                "title": "Invalid dates",
                "starts_at": now.isoformat(),
                "ends_at": (now - timedelta(minutes=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(invalid_dates.status_code, 400)
        self.assertIn("ends_at", invalid_dates.data)
