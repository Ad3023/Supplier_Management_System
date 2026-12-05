import secrets

from django.contrib.auth.hashers import make_password
from django.utils import timezone


def issue_buyer_api_key(buyer):
    prefix = secrets.token_hex(6)
    while buyer.__class__.objects.filter(api_key_prefix=prefix).exists():
        prefix = secrets.token_hex(6)
    api_key = f"b2b_{prefix}_{secrets.token_urlsafe(32)}"
    buyer.api_key_prefix = prefix
    buyer.api_key_hash = make_password(api_key)
    buyer.api_key_last_rotated_at = timezone.now()
    return api_key
