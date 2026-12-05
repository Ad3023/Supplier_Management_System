from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsSupplierAdmin
from .roles import MAIN_SUPPLIER_ADMIN_ROLE, SUPPLIER_ADMIN_ROLE, SUPPLIER_ROLE_NAMES
from .serializers import SupplierRoleSerializer, UserAccountSerializer

User = get_user_model()


class SupplierUserListView(generics.ListAPIView):
    serializer_class = UserAccountSerializer
    permission_classes = [IsSupplierAdmin]

    def get_queryset(self):
        return (
            User.objects.filter(groups__name__in=SUPPLIER_ROLE_NAMES)
            .distinct()
            .prefetch_related("groups")
            .order_by("username")
        )


class SupplierUserRoleView(APIView):
    permission_classes = [IsSupplierAdmin]

    @transaction.atomic
    def post(self, request, user_id):
        target = get_object_or_404(User.objects.select_for_update(), pk=user_id)
        if not target.groups.filter(name__in=SUPPLIER_ROLE_NAMES).exists():
            raise NotFound("Supplier user was not found.")

        serializer = SupplierRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        requested_role = serializer.validated_data["role"]
        is_current_admin = target.groups.filter(name=SUPPLIER_ADMIN_ROLE).exists()

        if target.groups.filter(name=MAIN_SUPPLIER_ADMIN_ROLE).exists():
            raise serializers.ValidationError(
                {"role": "The Main Supplier Admin role cannot be changed through this endpoint."}
            )

        if is_current_admin and requested_role != SUPPLIER_ADMIN_ROLE:
            Group.objects.select_for_update().get(name=SUPPLIER_ADMIN_ROLE)
            active_admin_count = User.objects.filter(
                is_active=True,
                groups__name=SUPPLIER_ADMIN_ROLE,
            ).distinct().count()
            if active_admin_count <= 1:
                raise serializers.ValidationError(
                    {"role": "The last active supplier administrator cannot be demoted."}
                )

        role_group, _ = Group.objects.get_or_create(name=requested_role)
        managed_groups = Group.objects.filter(name__in=SUPPLIER_ROLE_NAMES)
        target.groups.remove(*managed_groups)
        target.groups.add(role_group)
        return Response(UserAccountSerializer(target).data)
