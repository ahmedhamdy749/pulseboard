from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from workspaces.models import Workspace
from workspaces.permissions import (
    IsWorkspaceAdminOrOwner,
    IsWorkspaceEditor,
    IsWorkspaceMember,
)
from .models import ActivityLog, Comment, Issue, Project, Sprint
from .serializers import (
    ActivityLogSerializer,
    CommentSerializer,
    IssueSerializer,
    ProjectSerializer,
    SprintSerializer,
)
from .services import (
    broadcast_project_event,
    complete_sprint,
    create_comment,
    create_issue,
    start_sprint,
    update_issue,
)


def check_workspace_access(request, view, workspace, permission_cls):
    """دالة مساعدة موحدة للتحقق من صلاحية المستخدم داخل مساحة العمل."""
    perm = permission_cls()
    if not perm.has_object_permission(request, view, workspace):
        raise PermissionDenied(perm.message)


# ---------------------------------------------------------------------------
# 1. Projects Endpoints
# ---------------------------------------------------------------------------


class ProjectListCreateView(generics.ListCreateAPIView):
    """عرض المشاريع داخل Workspace أو إنشاء مشروع جديد."""

    serializer_class = ProjectSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_workspace(self):
        return get_object_or_404(Workspace, slug=self.kwargs["workspace_slug"])

    def get_queryset(self):
        workspace = self.get_workspace()
        check_workspace_access(self.request, self, workspace, IsWorkspaceMember)
        return workspace.projects.prefetch_related("issues")

    def perform_create(self, serializer):
        workspace = self.get_workspace()
        check_workspace_access(self.request, self, workspace, IsWorkspaceAdminOrOwner)
        serializer.save(workspace=workspace, created_by=self.request.user)


class ProjectDetailView(generics.RetrieveUpdateDestroyAPIView):
    """عرض أو تعديل أو حذف مشروع محدد."""

    serializer_class = ProjectSerializer
    lookup_url_kwarg = "project_id"
    queryset = Project.objects.select_related("workspace").prefetch_related("issues")

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated(), IsWorkspaceMember()]
        return [permissions.IsAuthenticated(), IsWorkspaceAdminOrOwner()]


# ---------------------------------------------------------------------------
# 2. Sprints Endpoints
# ---------------------------------------------------------------------------


class SprintListCreateView(generics.ListCreateAPIView):
    """عرض السبرنتات الخاصة بمشروع أو إنشاء سبرنت جديد."""

    serializer_class = SprintSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_project(self):
        return get_object_or_404(Project, id=self.kwargs["project_id"])

    def get_queryset(self):
        project = self.get_project()
        check_workspace_access(self.request, self, project.workspace, IsWorkspaceMember)
        return project.sprints.prefetch_related("issues")

    def perform_create(self, serializer):
        project = self.get_project()
        check_workspace_access(self.request, self, project.workspace, IsWorkspaceEditor)
        sprint = serializer.save(project=project)
        broadcast_project_event(
            project.id,
            "sprint.created",
            SprintSerializer(sprint).data,
        )


class SprintStartView(APIView):
    """تفعيل سبرنت مخطط له ليصبح ACTIVE."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, sprint_id):
        sprint = get_object_or_404(Sprint.objects.select_related("project__workspace"), id=sprint_id)
        check_workspace_access(request, self, sprint.workspace, IsWorkspaceEditor)

        updated_sprint = start_sprint(sprint=sprint, actor=request.user)
        data = SprintSerializer(updated_sprint).data
        broadcast_project_event(sprint.project_id, "sprint.started", data)
        return Response(data)


class SprintCompleteView(APIView):
    """إنهاء السبرنت النشط وترحيل التذاكر غير المكتملة إلى Backlog."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, sprint_id):
        sprint = get_object_or_404(Sprint.objects.select_related("project__workspace"), id=sprint_id)
        check_workspace_access(request, self, sprint.workspace, IsWorkspaceEditor)

        move_to_backlog = request.data.get("move_unfinished_to_backlog", True)
        updated_sprint = complete_sprint(
            sprint=sprint,
            actor=request.user,
            move_unfinished_to_backlog=bool(move_to_backlog),
        )
        data = SprintSerializer(updated_sprint).data
        broadcast_project_event(sprint.project_id, "sprint.completed", data)
        return Response(data)


# ---------------------------------------------------------------------------
# 3. Issues Endpoints (Kanban & Backlog)
# ---------------------------------------------------------------------------


class IssueListCreateView(generics.ListCreateAPIView):
    """عرض تذاكر المشروع (مع دعم الفلترة) أو إنشاء تذكرة جديدة."""

    serializer_class = IssueSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_project(self):
        return get_object_or_404(Project.objects.select_related("workspace"), id=self.kwargs["project_id"])

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["project"] = self.get_project()
        return context

    def get_queryset(self):
        project = self.get_project()
        check_workspace_access(self.request, self, project.workspace, IsWorkspaceMember)

        qs = (
            project.issues.select_related("project", "sprint", "reporter", "assignee")
            .prefetch_related("comments")
        )

        # فلاتر اختيارية للواجهة الأمامية (?sprint=<id> أو ?sprint=backlog أو ?status=TODO)
        sprint_param = self.request.query_params.get("sprint")
        if sprint_param == "backlog":
            qs = qs.filter(sprint__isnull=True)
        elif sprint_param:
            qs = qs.filter(sprint_id=sprint_param)

        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)

        assignee_param = self.request.query_params.get("assignee")
        if assignee_param:
            qs = qs.filter(assignee_id=assignee_param)

        return qs

    def perform_create(self, serializer):
        project = self.get_project()
        check_workspace_access(self.request, self, project.workspace, IsWorkspaceEditor)

        issue = create_issue(
            project=project,
            reporter=self.request.user,
            validated_data=serializer.validated_data,
        )
        serializer.instance = issue
        broadcast_project_event(
            project.id,
            "issue.created",
            IssueSerializer(issue).data,
        )


class IssueDetailView(generics.RetrieveUpdateDestroyAPIView):
    """عرض أو تحديث (سحب وإفلات / تعديل) أو حذف تذكرة محددة."""

    serializer_class = IssueSerializer
    lookup_url_kwarg = "issue_id"
    queryset = Issue.objects.select_related("project__workspace", "sprint", "reporter", "assignee")

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated(), IsWorkspaceMember()]
        return [permissions.IsAuthenticated(), IsWorkspaceEditor()]

    def perform_update(self, serializer):
        issue = update_issue(
            issue=self.get_object(),
            actor=self.request.user,
            validated_data=serializer.validated_data,
        )
        serializer.instance = issue
        broadcast_project_event(
            issue.project_id,
            "issue.updated",
            IssueSerializer(issue).data,
        )

    def perform_destroy(self, instance):
        project_id = instance.project_id
        issue_id = str(instance.id)
        instance.delete()
        broadcast_project_event(
            project_id,
            "issue.deleted",
            {"id": issue_id},
        )


# ---------------------------------------------------------------------------
# 4. Comments & Activity Feed Endpoints
# ---------------------------------------------------------------------------


class IssueCommentListCreateView(generics.ListCreateAPIView):
    """عرض تعليقات تذكرة أو إضافة تعليق جديد."""

    serializer_class = CommentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_issue(self):
        return get_object_or_404(Issue.objects.select_related("project__workspace"), id=self.kwargs["issue_id"])

    def get_queryset(self):
        issue = self.get_issue()
        check_workspace_access(self.request, self, issue.workspace, IsWorkspaceMember)
        return issue.comments.select_related("author")

    def perform_create(self, serializer):
        issue = self.get_issue()
        check_workspace_access(self.request, self, issue.workspace, IsWorkspaceEditor)

        comment = create_comment(
            issue=issue,
            author=self.request.user,
            body=serializer.validated_data["body"],
        )
        serializer.instance = comment
        broadcast_project_event(
            issue.project_id,
            "comment.created",
            CommentSerializer(comment).data,
        )


class ProjectActivityListView(generics.ListAPIView):
    """عرض آخر 50 نشاطاً داخل المشروع لشريط Live Activity Feed."""

    serializer_class = ActivityLogSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        project = get_object_or_404(Project.objects.select_related("workspace"), id=self.kwargs["project_id"])
        check_workspace_access(self.request, self, project.workspace, IsWorkspaceMember)
        return project.activities.select_related("actor")[:50]
