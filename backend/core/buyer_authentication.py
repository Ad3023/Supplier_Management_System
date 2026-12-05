from django.conf import settings
from django.contrib.auth.hashers import check_password
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import BusinessBuyer


class BuyerPrincipal:
    def __init__(self, buyer):
        self.buyer = buyer
        self.is_authenticated = True
        self.is_anonymous = False

    def __str__(self):
        return f"Business buyer {self.buyer.pk}"


class BuyerAPIKeyAuthentication(BaseAuthentication):
    header_name = "X-Buyer-API-Key"

    def authenticate(self, request):
        api_key = request.headers.get(self.header_name)
        if not api_key:
            return None
        if not settings.DEBUG and not request.is_secure():
            raise AuthenticationFailed("Buyer integrations must use HTTPS.")

        parts = api_key.split("_", 2)
        if len(parts) != 3 or parts[0] != "b2b":
            raise AuthenticationFailed("Invalid buyer API credentials.")

        try:
            buyer = BusinessBuyer.objects.get(
                api_key_prefix=parts[1],
                status=BusinessBuyer.Status.APPROVED,
            )
        except BusinessBuyer.DoesNotExist as error:
            raise AuthenticationFailed("Invalid buyer API credentials.") from error

        if not check_password(api_key, buyer.api_key_hash):
            raise AuthenticationFailed("Invalid buyer API credentials.")

        return BuyerPrincipal(buyer), buyer

    def authenticate_header(self, request):
        return self.header_name
