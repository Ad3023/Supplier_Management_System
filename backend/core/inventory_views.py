from django.db import transaction
from django.db.models import ExpressionWrapper, F, IntegerField, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response
from rest_framework.views import APIView

from .catalog_views import CatalogPagination
from .inventory_serializers import InventoryProductSerializer, InventoryUpdateSerializer
from .models import Product
from .permissions import IsSupplierMember


class InventoryListView(generics.ListAPIView):
    serializer_class = InventoryProductSerializer
    permission_classes = [IsSupplierMember]
    pagination_class = CatalogPagination
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "sku", "description", "category__name"]
    ordering_fields = ["name", "sku", "category__name"]
    ordering = ["name"]

    def get_queryset(self):
        queryset = Product.objects.select_related("category", "inventory").annotate(
            _physical=Coalesce(F("inventory__physical_stock"), Value(0)),
            _reserved=Coalesce(F("inventory__reserved_stock"), Value(0)),
            _minimum=Coalesce(F("inventory__minimum_stock_level"), Value(0)),
        ).annotate(
            _available=ExpressionWrapper(
                F("_physical") - F("_reserved"),
                output_field=IntegerField(),
            )
        )

        category_id = self.request.query_params.get("category")
        if category_id:
            try:
                queryset = queryset.filter(category_id=int(category_id))
            except ValueError:
                raise ValidationError({"category": "Enter a valid category ID."})

        stock_status = self.request.query_params.get("stock_status")
        if stock_status:
            if stock_status == "out_of_stock":
                queryset = queryset.filter(_available__lte=0)
            elif stock_status == "low_stock":
                queryset = queryset.filter(
                    _available__gt=0,
                    _available__lte=F("_minimum"),
                )
            elif stock_status == "in_stock":
                queryset = queryset.filter(_available__gt=F("_minimum"))
            else:
                raise ValidationError(
                    {"stock_status": "Choose in_stock, low_stock, or out_of_stock."}
                )
        return queryset


class InventoryDetailView(APIView):
    permission_classes = [IsSupplierMember]

    def get_product(self, product_id):
        return get_object_or_404(
            Product.objects.select_related("category", "inventory"),
            pk=product_id,
        )

    def get(self, request, product_id):
        product = self.get_product(product_id)
        return Response(InventoryProductSerializer(product).data)

    @transaction.atomic
    def patch(self, request, product_id):
        product = get_object_or_404(
            Product.objects.select_for_update().select_related("category"),
            pk=product_id,
        )
        serializer = InventoryUpdateSerializer(
            product,
            data=request.data,
            context={"product": product},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        updated_product = self.get_product(product_id)
        return Response(InventoryProductSerializer(updated_product).data)
