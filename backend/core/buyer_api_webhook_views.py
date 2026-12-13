from django.db import transaction
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .buyer_api_views import BuyerAPIBaseView
from .buyer_webhooks import derive_buyer_webhook_secret
from .models import BusinessBuyer


class BuyerWebhookConfigSerializer(serializers.Serializer):
    webhook_url = serializers.URLField(
        max_length=500,
        required=False,
        allow_blank=True,
    )

    def validate_webhook_url(self, value):
        if value and not value.lower().startswith("https://"):
            raise serializers.ValidationError(
                "Webhook URL must use HTTPS."
            )
        return value


class BuyerAPIWebhookConfigView(BuyerAPIBaseView, APIView):
    def get(self, request):
        buyer = request.auth

        return Response({
            "webhook_url": buyer.webhook_url,
            "configured": bool(buyer.webhook_url),
            "signing_secret": None,
            "message": "The signing secret is not returned after configuration.",
        })

    def put(self, request):
        buyer = request.auth
        serializer = BuyerWebhookConfigSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        webhook_url = serializer.validated_data.get(
            "webhook_url",
            buyer.webhook_url,
        )

        if not webhook_url:
            buyer.webhook_url = ""
            buyer.webhook_secret_nonce = ""
            buyer.save(update_fields=[
                "webhook_url",
                "webhook_secret_nonce",
                "updated_at",
            ])
            return Response({
                "configured": False,
                "message": "Webhook configuration removed.",
            })

        with transaction.atomic():
            buyer = BusinessBuyer.objects.select_for_update().get(
                pk=buyer.pk
            )
            nonce = __import__("secrets").token_urlsafe(32)
            secret = derive_buyer_webhook_secret(buyer.pk, nonce)

            buyer.webhook_url = webhook_url
            buyer.webhook_secret_nonce = nonce
            buyer.save(update_fields=[
                "webhook_url",
                "webhook_secret_nonce",
                "updated_at",
            ])

        return Response({
            "configured": True,
            "webhook_url": buyer.webhook_url,
            "signing_secret": secret,
            "message": "Save this signing secret securely. It will not be shown again.",
        }, status=status.HTTP_200_OK)
