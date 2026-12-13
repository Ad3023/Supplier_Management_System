from rest_framework.permissions import BasePermission

from .models import BusinessBuyer
from .roles import (
    BUSINESS_BUYER_ROLE,
    MAIN_SUPPLIER_ADMIN_ROLE,
    SUPPLIER_ADMIN_ROLE,
    SUPPLIER_ROLE_NAMES,
)


class IsSupplierMember(BasePermission):
    message = "A supplier account is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                user.is_superuser
                or user.groups.filter(name__in=SUPPLIER_ROLE_NAMES).exists()
            )
        )


class IsSupplierAdmin(IsSupplierMember):
    message = "Supplier administrator access is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                user.is_superuser
                or user.groups.filter(
                    name__in=(MAIN_SUPPLIER_ADMIN_ROLE, SUPPLIER_ADMIN_ROLE)
                ).exists()
            )
        )


class IsMainSupplierAdmin(BasePermission):
    message = "Main supplier administrator access is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.groups.filter(name=MAIN_SUPPLIER_ADMIN_ROLE).exists()
        )


class IsBusinessBuyer(BasePermission):
    message = "An approved business buyer account is required."

    def has_permission(self, request, view):
        user = request.user
        if (
            not user
            or not user.is_authenticated
            or not user.groups.filter(name=BUSINESS_BUYER_ROLE).exists()
        ):
            return False
        try:
            buyer = user.business_buyer_account
        except BusinessBuyer.DoesNotExist:
            return False
        return buyer.status == BusinessBuyer.Status.APPROVED



class IsBuyerAPIKey(BasePermission):
    message = "A valid approved buyer API key is required."

    def has_permission(self, request, view):
        buyer = request.auth
        return bool(
            isinstance(buyer, BusinessBuyer)
            and buyer.status == BusinessBuyer.Status.APPROVED
            and request.user
            and request.user.is_authenticated
        )
