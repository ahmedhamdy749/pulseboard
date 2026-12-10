from django.contrib.auth import get_user_model
from rest_framework import serializers
from .models import Workspace, WorkspaceMember

User = get_user_model()


class WorkspaceMemberSerializer(serializers.ModelSerializer):
    """عرض بيانات عضو داخل مساحة العمل مع تفاصيل حسابه."""

    email = serializers.EmailField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    avatar_color = serializers.CharField(source="user.avatar_color", read_only=True)

    class Meta:
        model = WorkspaceMember
        fields = [
            "id",
            "user",
            "email",
            "full_name",
            "avatar_color",
            "role",
            "joined_at",
        ]
        read_only_fields = ["id", "user", "joined_at"]


class AddWorkspaceMemberSerializer(serializers.Serializer):
    """إضافة مستخدم موجود عبر البريد الإلكتروني وتحديد دوره."""

    email = serializers.EmailField()
    role = serializers.ChoiceField(
        choices=[
            WorkspaceMember.Role.ADMIN,
            WorkspaceMember.Role.MEMBER,
            WorkspaceMember.Role.VIEWER,
        ],
        default=WorkspaceMember.Role.MEMBER,
    )

    def validate_email(self, value):
        normalized_email = value.strip().lower()
        try:
            user = User.objects.get(email__iexact=normalized_email)
        except User.DoesNotExist:
            raise serializers.ValidationError("لا يوجد مستخدم مسجل بهذا البريد الإلكتروني.")
        self.context["target_user"] = user
        return normalized_email


class WorkspaceSerializer(serializers.ModelSerializer):
    """عرض أو إنشاء مساحة عمل مع إبراز دور المستخدم الحالي فيها."""

    owner_email = serializers.EmailField(source="owner.email", read_only=True)
    my_role = serializers.SerializerMethodField()
    members_count = serializers.IntegerField(source="memberships.count", read_only=True)

    class Meta:
        model = Workspace
        fields = [
            "id",
            "name",
            "slug",
            "owner",
            "owner_email",
            "my_role",
            "members_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "owner", "created_at", "updated_at"]

    def get_my_role(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        membership = getattr(request, "workspace_membership", None)
        if membership and membership.workspace_id == obj.id:
            return membership.role
        found = obj.memberships.filter(user=request.user).first()
        return found.role if found else None