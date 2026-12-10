from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import WholesaleOrder, WholesaleOrderItem
from .permissions import IsSupplierAdmin


class ReportsAnalyticsView(APIView):
    permission_classes = [IsAuthenticated, IsSupplierAdmin]

    def get(self, request):
        today = timezone.localdate()
        period = request.query_params.get("period", "30d")

        if period == "today":
            start_date = today
            end_date = today
        elif period == "7d":
            start_date = today - timedelta(days=6)
            end_date = today
        elif period == "30d":
            start_date = today - timedelta(days=29)
            end_date = today
        elif period == "90d":
            start_date = today - timedelta(days=89)
            end_date = today
        elif period == "custom":
            start_date = parse_date(request.query_params.get("start_date", ""))
            end_date = parse_date(request.query_params.get("end_date", ""))
            if not start_date or not end_date or start_date > end_date:
                raise ValidationError({
                    "date_range": "Provide valid start_date and end_date. Start must not be after end."
                })
        else:
            raise ValidationError({"period": "Choose today, 7d, 30d, 90d, or custom."})

        orders = WholesaleOrder.objects.filter(
            created_at__date__gte=start_date,
            created_at__date__lte=end_date,
        )
        paid_orders = orders.filter(
            payment_status=WholesaleOrder.PaymentStatus.PAID,
        )

        status_counts = {
            row["status"]: row["count"]
            for row in orders.values("status").annotate(count=Count("id"))
        }
        for value, _label in WholesaleOrder.Status.choices:
            status_counts.setdefault(value, 0)

        revenue_by_currency = list(
            paid_orders.values("currency").annotate(
                revenue=Sum("total"),
                orders=Count("id"),
            ).order_by("currency")
        )

        sales_trend = list(
            paid_orders.annotate(day=TruncDate("created_at")).values(
                "day", "currency"
            ).annotate(
                revenue=Sum("total"),
                orders=Count("id"),
            ).order_by("day", "currency")
        )

        top_products = list(
            WholesaleOrderItem.objects.filter(
                order__in=paid_orders,
            ).values("product_name", "sku").annotate(
                quantity_sold=Sum("quantity"),
                revenue=Sum("line_total"),
            ).order_by("-quantity_sold", "product_name")[:10]
        )

        return Response({
            "period": period,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "summary": {
                "total_orders": orders.count(),
                "paid_orders": paid_orders.count(),
                "pending_orders": orders.filter(
                    payment_status=WholesaleOrder.PaymentStatus.PENDING
                ).count(),
                "completed_orders": orders.filter(
                    status=WholesaleOrder.Status.DELIVERED
                ).count(),
                "cancelled_orders": orders.filter(
                    status=WholesaleOrder.Status.CANCELLED
                ).count(),
            },
            "status_counts": status_counts,
            "revenue_by_currency": revenue_by_currency,
            "sales_trend": sales_trend,
            "top_products": top_products,
        })
