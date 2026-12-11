from rest_framework import serializers
from workspaces.models import WorkspaceMember
from .models import ActivityLog, Comment, Issue, Project, Sprint


class UserMiniSerializer(serializers.Serializer):
    """عرض مختصر وخفيف لبيانات المستخدم داخل التذاكر والتعليقات."""

    id = serializers.UUIDField(read_only=True)
    email = serializers.EmailField(read_only=True)
    full_name = serializers.CharField(read_only=True)
    avatar_color = serializers.CharField(read_only=True)


class ProjectSerializer(serializers.ModelSerializer):
    """عرض وإنشاء المشاريع داخل مساحة العمل."""

    issues_count = serializers.IntegerField(source="issues.count", read_only=True)

    class Meta:
        model = Project
        fields = [
            "id",
            "workspace",
            "name",
            "key",
            "description",
            "created_by",
            "issues_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "workspace", "created_by", "created_at", "updated_at"]

    def validate_key(self, value):
        cleaned = value.strip().upper()
        if not cleaned.isalnum():
            raise serializers.ValidationError("مفتاح المشروع يجب أن يحتوي على حروف وأرقام فقط.")
        return cleaned


class SprintSerializer(serializers.ModelSerializer):
    """عرض وإنشاء وتعديل السبرنت."""

    issues_count = serializers.IntegerField(source="issues.count", read_only=True)

    class Meta:
        model = Sprint
        fields = [
            "id",
            "project",
            "name",
            "goal",
            "status",
            "start_date",
            "end_date",
            "issues_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "project", "status", "created_at", "updated_at"]

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "تاريخ النهاية يجب أن يكون بعد تاريخ البداية."})
        return attrs


class IssueSerializer(serializers.ModelSerializer):
    """عرض وإنشاء وتحديث التذاكر على لوحة Kanban."""

    code = serializers.CharField(read_only=True)
    reporter_detail = UserMiniSerializer(source="reporter", read_only=True)
    assignee_detail = UserMiniSerializer(source="assignee", read_only=True)
    comments_count = serializers.IntegerField(source="comments.count", read_only=True)

    class Meta:
        model = Issue
        fields = [
            "id",
            "code",
            "number",
            "project",
            "sprint",
            "title",
            "description",
            "issue_type",
            "status",
            "priority",
            "position",
            "reporter",
            "reporter_detail",
            "assignee",
            "assignee_detail",
            "story_points",
            "comments_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "code", "number", "project", "reporter", "created_at", "updated_at"]

    def validate(self, attrs):
        project = self.context.get("project") or getattr(self.instance, "project", None)
        sprint = attrs.get("sprint")
        assignee = attrs.get("assignee")

        # منع ربط التذكرة بسبرنت تابع لمشروع آخر
        if sprint and project and sprint.project_id != project.id:
            raise serializers.ValidationError({"sprint": "هذا السبرنت لا ينتمي إلى نفس المشروع."})

        # منع إسناد التذكرة لمستخدم خارج مساحة العمل
        if assignee and project:
            is_member = WorkspaceMember.objects.filter(
                workspace=project.workspace, user=assignee
            ).exists()
            if not is_member:
                raise serializers.ValidationError(
                    {"assignee": "الشخص المكلف يجب أن يكون عضواً في مساحة العمل."}
                )

        return attrs


class CommentSerializer(serializers.ModelSerializer):
    """عرض وإنشاء التعليقات على التذكرة."""

    author_detail = UserMiniSerializer(source="author", read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "issue", "author", "author_detail", "body", "created_at", "updated_at"]
        read_only_fields = ["id", "issue", "author", "created_at", "updated_at"]


class ActivityLogSerializer(serializers.ModelSerializer):
    """عرض سجل النشاط اللحظي للمشروع."""

    actor_detail = UserMiniSerializer(source="actor", read_only=True)

    class Meta:
        model = ActivityLog
        fields = ["id", "project", "issue", "actor_detail", "action", "metadata", "created_at"]
        read_only_fields = fields