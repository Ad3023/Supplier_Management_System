import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import socket
import ssl
import time
from urllib.parse import urlsplit

from django.conf import settings


class BuyerWebhookDeliveryError(Exception):
    pass


def derive_buyer_webhook_secret(buyer_id, nonce):
    message = f"buyer-webhook:v1:{buyer_id}:{nonce}".encode("utf-8")
    digest = hmac.new(settings.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _resolve_public_address(host, port):
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            results = socket.getaddrinfo(
                host,
                port,
                type=socket.SOCK_STREAM,
            )
        except OSError as error:
            raise BuyerWebhookDeliveryError(
                "The buyer webhook hostname could not be resolved."
            ) from error
        addresses = list({
            ipaddress.ip_address(result[4][0])
            for result in results
        })
    if not addresses or any(not address.is_global for address in addresses):
        raise BuyerWebhookDeliveryError(
            "The buyer webhook hostname must resolve only to public IP addresses."
        )
    return str(addresses[0])


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, address, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection(
            (self.address, self.port),
            timeout=self.timeout,
            source_address=self.source_address,
        )
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def deliver_buyer_webhook(event):
    parsed = urlsplit(event.target_url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise BuyerWebhookDeliveryError(
            "The buyer webhook target must be an HTTPS URL without credentials or a fragment."
        )

    registered = urlsplit(event.buyer.api_base_url)
    if (
        not registered.hostname
        or parsed.hostname.casefold() != registered.hostname.casefold()
    ):
        raise BuyerWebhookDeliveryError(
            "The buyer webhook host no longer matches its approved integration host."
        )

    port = parsed.port or 443
    address = _resolve_public_address(parsed.hostname, port)
    body = json.dumps(
        event.payload,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    timestamp = str(int(time.time()))
    secret = derive_buyer_webhook_secret(event.buyer_id, event.signing_nonce)
    signature = hmac.new(
        secret.encode("ascii"),
        timestamp.encode("ascii") + b"." + body,
        hashlib.sha256,
    ).hexdigest()

    target = parsed.path or "/"
    if parsed.query:
        target = f"{target}?{parsed.query}"
    connection = _PinnedHTTPSConnection(
        parsed.hostname,
        port,
        address,
        timeout=10,
    )
    try:
        connection.request(
            "POST",
            target,
            body=body,
            headers={
                "Content-Type": "application/json",
                "X-Supplier-Event": event.event_type,
                "X-Supplier-Event-ID": str(event.event_id),
                "X-Supplier-Timestamp": timestamp,
                "X-Supplier-Signature": f"sha256={signature}",
            },
        )
        response = connection.getresponse()
        response.read(64 * 1024)
        if response.status < 200 or response.status >= 300:
            raise BuyerWebhookDeliveryError(
                f"The buyer webhook returned HTTP {response.status}."
            )
    except (OSError, ssl.SSLError, http.client.HTTPException) as error:
        raise BuyerWebhookDeliveryError(
            f"The buyer webhook request failed: {error.__class__.__name__}."
        ) from error
    finally:
        connection.close()
