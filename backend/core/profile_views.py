from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from .business_serializers import SupplierProfileSerializer
from .models import SupplierProfile
from .permissions import IsSupplierAdmin, IsSupplierMember


class SupplierProfileView(APIView):
    def get_permissions(self):
        permission = IsSupplierMember if self.request.method == "GET" else IsSupplierAdmin
        return [permission()]

    def get(self, request):
        profile = SupplierProfile.objects.filter(profile_key="primary").first()
        return Response(
            {"profile": SupplierProfileSerializer(profile).data if profile else None}
        )

    @transaction.atomic
    def put(self, request):
        serializer = SupplierProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile, created = SupplierProfile.objects.update_or_create(
            profile_key="primary",
            defaults={**serializer.validated_data, "updated_by": request.user},
        )
        return Response(
            {"profile": SupplierProfileSerializer(profile).data},
            status=201 if created else 200,
        )

    def patch(self, request):
        profile = get_object_or_404(SupplierProfile, profile_key="primary")
        serializer = SupplierProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return Response({"profile": serializer.data})
