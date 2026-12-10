from rest_framework import permissions
from .models import WorkspaceMember


def get_workspace_membership(user, workspace):
    """جلب سجل عضوية المستخدم في مساحة العمل، أو None إذا لم يكن عضواً."""
    if not user or not user.is_authenticated or not workspace:
        return None
    return WorkspaceMember.objects.filter(workspace=workspace, user=user).first()


class IsWorkspaceMember(permissions.BasePermission):
    """يسمح بالوصول فقط للأعضاء المسجلين داخل مساحة العمل."""

    message = "لست عضواً في مساحة العمل هذه."

    def has_object_permission(self, request, view, obj):
        workspace = getattr(obj, "workspace", obj)
        membership = get_workspace_membership(request.user, workspace)
        if not membership:
            return False
        request.workspace_membership = membership
        return True


class IsWorkspaceEditor(permissions.BasePermission):
    """يسمح بالقراءة لجميع الأعضاء، والتعديل/الإنشاء لـ OWNER و ADMIN و MEMBER فقط."""

    message = "صلاحياتك الحالية (Viewer) تتيح القراءة فقط."

    def has_object_permission(self, request, view, obj):
        workspace = getattr(obj, "workspace", obj)
        membership = get_workspace_membership(request.user, workspace)
        if not membership:
            return False

        request.workspace_membership = membership

        if request.method in permissions.SAFE_METHODS:
            return True

        return membership.role in {
            WorkspaceMember.Role.OWNER,
            WorkspaceMember.Role.ADMIN,
            WorkspaceMember.Role.MEMBER,
        }


class IsWorkspaceAdminOrOwner(permissions.BasePermission):
    """يسمح بالإدارة فقط لمالك مساحة العمل (OWNER) أو المشرف (ADMIN)."""

    message = "هذا الإجراء متاح فقط لـ Owner أو Admin في مساحة العمل."

    def has_object_permission(self, request, view, obj):
        workspace = getattr(obj, "workspace", obj)
        membership = get_workspace_membership(request.user, workspace)
        if not membership:
            return False

        request.workspace_membership = membership
        return membership.role in {
            WorkspaceMember.Role.OWNER,
            WorkspaceMember.Role.ADMIN,
        }