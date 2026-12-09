
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AdminNotification
from .permissions import IsSupplierAdmin


class AdminNotificationListView(APIView):
    permission_classes = [IsAuthenticated, IsSupplierAdmin]

    def get(self, request):
        notifications = AdminNotification.objects.filter(
            recipient=request.user
        ).select_related("buyer")

        unread_count = notifications.filter(is_read=False).count()

        results = [
            {
                "id": notification.id,
                "title": notification.title,
                "message": notification.message,
                "link": notification.link,
                "is_read": notification.is_read,
                "buyer_id": notification.buyer_id,
                "created_at": notification.created_at,
            }
            for notification in notifications[:100]
        ]

        return Response({
            "notifications": results,
            "unread_count": unread_count,
        })


class AdminNotificationMarkReadView(APIView):
    permission_classes = [IsAuthenticated, IsSupplierAdmin]

    def post(self, request, notification_id):
        notification = get_object_or_404(
            AdminNotification,
            pk=notification_id,
            recipient=request.user,
        )

        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])

        return Response({
            "detail": "Notification marked as read.",
            "notification_id": notification.id,
            "is_read": notification.is_read,
        }, status=status.HTTP_200_OK)
