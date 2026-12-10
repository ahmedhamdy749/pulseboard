from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Workspace, WorkspaceMember
from .permissions import IsWorkspaceAdminOrOwner, IsWorkspaceMember
from .serializers import (
    AddWorkspaceMemberSerializer,
    WorkspaceMemberSerializer,
    WorkspaceSerializer,
)


class WorkspaceListCreateView(generics.ListCreateAPIView):
    """عرض مساحات العمل التي ينتمي إليها المستخدم، أو إنشاء مساحة عمل جديدة."""

    serializer_class = WorkspaceSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Workspace.objects.filter(memberships__user=self.request.user)
            .select_related("owner")
            .prefetch_related("memberships")
            .distinct()
        )

    @transaction.atomic
    def perform_create(self, serializer):
        workspace = serializer.save(owner=self.request.user)
        # تلقائياً يصبح منشئ المساحة عضواً بدور OWNER
        WorkspaceMember.objects.create(
            workspace=workspace,
            user=self.request.user,
            role=WorkspaceMember.Role.OWNER,
        )


class WorkspaceDetailView(generics.RetrieveUpdateDestroyAPIView):
    """قراءة أو تعديل أو حذف مساحة عمل محددة."""

    serializer_class = WorkspaceSerializer
    lookup_field = "slug"
    queryset = Workspace.objects.select_related("owner").prefetch_related("memberships")

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated(), IsWorkspaceMember()]
        return [permissions.IsAuthenticated(), IsWorkspaceAdminOrOwner()]

    def perform_destroy(self, instance):
        membership = getattr(self.request, "workspace_membership", None)
        if not membership or membership.role != WorkspaceMember.Role.OWNER:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("حذف مساحة العمل متاح فقط لـ Owner.")
        instance.delete()


class WorkspaceMemberListAddView(APIView):
    """عرض أعضاء مساحة العمل أو إضافة عضو جديد إليها."""

    def get_workspace(self, slug):
        return get_object_or_404(Workspace, slug=slug)

    def get(self, request, slug):
        workspace = self.get_workspace(slug)
        perm = IsWorkspaceMember()
        if not perm.has_object_permission(request, self, workspace):
            return Response({"detail": perm.message}, status=status.HTTP_403_FORBIDDEN)

        members = workspace.memberships.select_related("user")
        serializer = WorkspaceMemberSerializer(members, many=True)
        return Response(serializer.data)

    def post(self, request, slug):
        workspace = self.get_workspace(slug)
        perm = IsWorkspaceAdminOrOwner()
        if not perm.has_object_permission(request, self, workspace):
            return Response({"detail": perm.message}, status=status.HTTP_403_FORBIDDEN)

        serializer = AddWorkspaceMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        target_user = serializer.context["target_user"]
        role = serializer.validated_data["role"]

        if WorkspaceMember.objects.filter(workspace=workspace, user=target_user).exists():
            return Response(
                {"detail": "هذا المستخدم عضو بالفعل في مساحة العمل."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        member = WorkspaceMember.objects.create(
            workspace=workspace,
            user=target_user,
            role=role,
        )
        return Response(
            WorkspaceMemberSerializer(member).data,
            status=status.HTTP_201_CREATED,
        )