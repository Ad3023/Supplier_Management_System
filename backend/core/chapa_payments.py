import hashlib
import hmac
import json
import uuid
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from .models import WholesaleOrder, WholesalePayment
from .order_services import cancel_unpaid_order

CHAPA_API_URL = "https://api.chapa.co/v1/transaction"


class ChapaAPIError(Exception):
    pass


class ChapaPendingPayment(Exception):
    pass


class ChapaUnavailable(APIException):
    status_code = 503
    default_detail = "Chapa is temporarily unavailable. Please try again."
    default_code = "chapa_unavailable"


def chapa_api_request(method, path, payload=None):
    if not settings.CHAPA_SECRET_KEY:
        raise ChapaAPIError("Chapa payment credentials are not configured.")

    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = Request(f"{CHAPA_API_URL}/{path.lstrip('/')}", data=body, headers=headers, method=method)

    try:
        with urlopen(request, timeout=settings.CHAPA_TIMEOUT) as response:
            raw_response = response.read(1_000_001)
    except HTTPError as exc:
        if method == "GET" and path.startswith("verify/") and exc.code == 404:
            try:
                error_data = json.loads(exc.read())
            except (json.JSONDecodeError, UnicodeDecodeError):
                error_data = {}
            if (
                isinstance(error_data, dict)
                and error_data.get("message") == "Payment not paid yet"
            ):
                raise ChapaPendingPayment from exc
        raise ChapaAPIError("Chapa rejected the payment request.") from exc
    except (TimeoutError, URLError) as exc:
        raise ChapaAPIError("Could not reach Chapa. Please try again.") from exc

    if len(raw_response) > 1_000_000:
        raise ChapaAPIError("Chapa returned an unexpectedly large response.")
    try:
        response_data = json.loads(raw_response)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ChapaAPIError("Chapa returned an invalid response.") from exc
    if not isinstance(response_data, dict):
        raise ChapaAPIError("Chapa returned an invalid response.")
    return response_data


def _checkout_url(response_data):
    data = response_data.get("data")
    checkout_url = data.get("checkout_url") if isinstance(data, dict) else None
    if response_data.get("status") != "success" or not isinstance(checkout_url, str):
        raise ChapaAPIError("Chapa could not create a checkout session.")
    parsed = urlsplit(checkout_url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "checkout.chapa.co"
        or not parsed.path.startswith("/checkout/payment/")
    ):
        raise ChapaAPIError("Chapa returned an invalid checkout link.")
    return checkout_url


def _return_url(order):
    parts = urlsplit(settings.CHAPA_RETURN_URL)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query.extend(
        [
            ("payment_return", "1"),
            ("order", str(order.order_number)),
        ]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def initialize_chapa_payment(order_number, buyer):
    if not settings.CHAPA_SECRET_KEY:
        raise ChapaUnavailable("Chapa payment credentials are not configured.")
    if not settings.CHAPA_CALLBACK_URL:
        raise ChapaUnavailable("Set CHAPA_CALLBACK_URL to a publicly reachable HTTPS callback URL.")
    callback = urlsplit(settings.CHAPA_CALLBACK_URL)
    if callback.scheme != "https" or not callback.netloc:
        raise ChapaUnavailable("CHAPA_CALLBACK_URL must be a publicly reachable HTTPS URL.")

    provider_error = None
    payment = None
    with transaction.atomic():
        order = get_object_or_404(
            WholesaleOrder.objects.select_for_update(),
            order_number=order_number,
            buyer=buyer,
        )
        if (
            order.status != WholesaleOrder.Status.AWAITING_PAYMENT
            or order.payment_status != WholesaleOrder.PaymentStatus.PENDING
        ):
            raise ValidationError({"status": "This order is not awaiting payment."})

        payment = (
            WholesalePayment.objects.select_for_update()
            .filter(order=order, status=WholesalePayment.Status.PENDING)
            .first()
        )
        if payment and payment.checkout_url:
            return {"checkout_url": payment.checkout_url}
        if payment is None:
            payment = WholesalePayment.objects.create(
                order=order,
                tx_ref=f"b2b-{order.order_number.hex}-{uuid.uuid4().hex[:12]}",
            )

        name_parts = buyer.contact_name.strip().split(maxsplit=1)
        payload = {
            "amount": f"{order.total:.2f}",
            "currency": order.currency,
            "email": buyer.email,
            "first_name": name_parts[0] if name_parts else buyer.company_name,
            "last_name": name_parts[1] if len(name_parts) > 1 else "Buyer",
            "tx_ref": payment.tx_ref,
            "callback_url": settings.CHAPA_CALLBACK_URL,
            "return_url": _return_url(order),
            "customization": {
                "title": "Wholesale order payment",
                "description": f"Order {order.order_number}",
            },
        }
        try:
            response_data = chapa_api_request(
                "POST",
                "initialize",
                payload,
            )
            checkout_url = _checkout_url(response_data)
        except ChapaAPIError as exc:
            provider_error = exc
        else:
            payment.checkout_url = checkout_url
            payment.save(update_fields=["checkout_url", "updated_at"])

    if provider_error:
        raise ChapaUnavailable(str(provider_error)) from provider_error
    return {"checkout_url": payment.checkout_url}


def _apply_verification(payment, order, response_data):
    response_status = str(response_data.get("status", "")).lower()
    if response_status == "pending" and response_data.get("data") is None:
        payment.verified_at = timezone.now()
        payment.save(update_fields=["verified_at", "updated_at"])
        return payment.status
    if response_status not in {"success", "failed", "pending"}:
        raise ChapaAPIError("Chapa could not verify this transaction.")
    data = response_data.get("data")
    if not isinstance(data, dict) or data.get("tx_ref") != payment.tx_ref:
        raise ChapaAPIError("Chapa returned transaction details that do not match this order.")

    provider_status = str(data.get("status", response_status)).lower()
    if provider_status != response_status:
        raise ChapaAPIError("Chapa returned inconsistent transaction statuses.")
    if provider_status == "success":
        try:
            amount = Decimal(str(data["amount"]))
        except (KeyError, InvalidOperation, TypeError) as exc:
            raise ChapaAPIError("Chapa returned an invalid transaction amount.") from exc
        if (
            not amount.is_finite()
            or amount != order.total
            or data.get("currency") != order.currency
        ):
            raise ChapaAPIError("The verified amount or currency does not match the order.")

        payment.status = WholesalePayment.Status.SUCCEEDED
        payment.provider_reference = str(data.get("reference", ""))[:120]
        payment.verified_at = timezone.now()
        payment.save(
            update_fields=["status", "provider_reference", "verified_at", "updated_at"]
        )
        if order.status == WholesaleOrder.Status.CANCELLED:
            order.payment_status = WholesaleOrder.PaymentStatus.REFUND_REQUIRED
            order.save(update_fields=["payment_status", "updated_at"])
        elif order.payment_status != WholesaleOrder.PaymentStatus.PAID:
            order.status = WholesaleOrder.Status.CONFIRMED
            order.payment_status = WholesaleOrder.PaymentStatus.PAID
            order.save(update_fields=["status", "payment_status", "updated_at"])
        return payment.status

    if provider_status in {"failed", "cancelled"}:
        payment.status = (
            WholesalePayment.Status.CANCELLED
            if provider_status == "cancelled"
            else WholesalePayment.Status.FAILED
        )
        payment.verified_at = timezone.now()
        payment.save(update_fields=["status", "verified_at", "updated_at"])
        return payment.status

    if provider_status != "pending":
        raise ChapaAPIError("Chapa returned an unrecognized transaction status.")
    payment.verified_at = timezone.now()
    payment.save(update_fields=["verified_at", "updated_at"])
    return payment.status


@transaction.atomic
def verify_chapa_payment(order_number, *, buyer=None, tx_ref=None):
    orders = WholesaleOrder.objects.select_for_update().filter(order_number=order_number)
    if buyer is not None:
        orders = orders.filter(buyer=buyer)
    order = orders.first()
    if order is None:
        raise ValidationError({"detail": "This order does not exist."})

    payments = order.payments.select_for_update()
    if tx_ref:
        payments = payments.filter(tx_ref=tx_ref)
    payment = payments.order_by("-created_at", "-id").first()
    if payment is None:
        raise ValidationError({"payment": "No Chapa payment attempt exists for this order."})
    if payment.status == WholesalePayment.Status.SUCCEEDED:
        return payment

    try:
        response_data = chapa_api_request("GET", f"verify/{payment.tx_ref}")
        _apply_verification(payment, order, response_data)
    except ChapaPendingPayment:
        payment.verified_at = timezone.now()
        payment.save(update_fields=["verified_at", "updated_at"])
    except ChapaAPIError as exc:
        raise ChapaUnavailable(str(exc)) from exc
    return payment


@transaction.atomic
def cancel_chapa_payment_attempt(payment_id):
    payment_order_id = WholesalePayment.objects.values_list("order_id", flat=True).get(pk=payment_id)
    order = WholesaleOrder.objects.select_for_update().get(pk=payment_order_id)
    payment = WholesalePayment.objects.select_for_update().get(pk=payment_id)
    if payment.status != WholesalePayment.Status.PENDING:
        return
    if order.status != WholesaleOrder.Status.AWAITING_PAYMENT:
        raise ValidationError({"status": "Only unpaid orders can cancel a payment session."})

    try:
        response_data = chapa_api_request("PUT", f"cancel/{payment.tx_ref}")
    except ChapaAPIError:
        response_data = {}

    if response_data.get("status") == "success":
        payment.status = WholesalePayment.Status.CANCELLED
        payment.verified_at = timezone.now()
        payment.save(update_fields=["status", "verified_at", "updated_at"])
        return

    try:
        verification = chapa_api_request("GET", f"verify/{payment.tx_ref}")
        _apply_verification(payment, order, verification)
    except ChapaPendingPayment:
        raise ChapaUnavailable(
            "Chapa still reports this payment as pending. The order reservation was kept."
        )
    except ChapaAPIError as exc:
        raise ChapaUnavailable(str(exc)) from exc

    if payment.status == WholesalePayment.Status.PENDING:
        raise ChapaUnavailable(
            "Chapa has not confirmed cancellation. The order reservation was kept."
        )


def cancel_order_with_chapa(order_number, *, buyer=None):
    orders = WholesaleOrder.objects.filter(order_number=order_number)
    if buyer is not None:
        orders = orders.filter(buyer=buyer)
    order = orders.first()
    if order is None:
        raise ValidationError({"detail": "This order does not exist."})

    pending_payment_ids = list(
        order.payments.filter(status=WholesalePayment.Status.PENDING)
        .values_list("pk", flat=True)
    )
    for payment_id in pending_payment_ids:
        cancel_chapa_payment_attempt(payment_id)
    return cancel_unpaid_order(order_number, buyer=buyer)


def valid_chapa_webhook_signature(raw_body, headers):
    if not settings.CHAPA_WEBHOOK_SECRET:
        return False
    secret = settings.CHAPA_WEBHOOK_SECRET.encode("utf-8")
    payload_signatures = [hmac.new(secret, raw_body, hashlib.sha256).hexdigest()]
    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        payload = None
    if payload is not None:
        canonical_body = json.dumps(
            payload,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        payload_signatures.append(
            hmac.new(secret, canonical_body, hashlib.sha256).hexdigest()
        )
    secret_signature = hmac.new(secret, secret, hashlib.sha256).hexdigest()
    return (
        any(
            hmac.compare_digest(headers.get("x-chapa-signature", ""), signature)
            for signature in payload_signatures
        )
        or hmac.compare_digest(headers.get("chapa-signature", ""), secret_signature)
    )
