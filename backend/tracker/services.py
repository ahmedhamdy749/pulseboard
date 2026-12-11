from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from rest_framework.exceptions import ValidationError

from .models import ActivityLog, Comment, Issue, Project, Sprint


def broadcast_project_event(project_id, event_type, payload):
    """
    بث أي حدث لحظي إلى مجموعة WebSocket الخاصة بالمشروع عبر Redis Channel Layer.
    """
    channel_layer = get_channel_layer()
    if not channel_layer:
        return

    group_name = f"project_{project_id}"
    async_to_sync(channel_layer.group_send)(
        group_name,
        {
            "type": "project.event",
            "event": event_type,
            "payload": payload,
        },
    )


def log_activity(*, project, actor, action, issue=None, metadata=None):
    """إنشاء سجل تدقيق (Audit Log) مرتبط بالمشروع ومساحة العمل."""
    return ActivityLog.objects.create(
        workspace=project.workspace,
        project=project,
        issue=issue,
        actor=actor,
        action=action,
        metadata=metadata or {},
    )


@transaction.atomic
def create_issue(*, project, reporter, validated_data):
    """إنشاء تذكرة جديدة وتسجيل نشاط الإنشاء."""
    issue = Issue.objects.create(
        project=project,
        reporter=reporter,
        **validated_data,
    )
    log_activity(
        project=project,
        actor=reporter,
        issue=issue,
        action="issue.created",
        metadata={
            "code": issue.code,
            "title": issue.title,
            "status": issue.status,
            "priority": issue.priority,
        },
    )
    return issue


@transaction.atomic
def update_issue(*, issue, actor, validated_data):
    """
    تحديث بيانات التذكرة أو نقلها على لوحة Kanban (Status / Position / Sprint / Assignee)
    مع تسجيل الفروقات الدقيقة في سجل النشاط.
    """
    changes = {}
    tracked_fields = ["status", "priority", "assignee", "sprint", "title", "story_points"]

    for field in tracked_fields:
        if field in validated_data:
            old_val = getattr(issue, field)
            new_val = validated_data[field]
            if old_val != new_val:
                changes[field] = {
                    "from": str(old_val) if old_val is not None else None,
                    "to": str(new_val) if new_val is not None else None,
                }

    for attr, value in validated_data.items():
        setattr(issue, attr, value)
    issue.save()

    if changes:
        action = "issue.moved" if "status" in changes else "issue.updated"
        log_activity(
            project=issue.project,
            actor=actor,
            issue=issue,
            action=action,
            metadata={
                "code": issue.code,
                "changes": changes,
            },
        )

    return issue


@transaction.atomic
def start_sprint(*, sprint, actor):
    """
    تفعيل Sprint مخطط له مع التحقق من عدم وجود Sprint نشط آخر في نفس المشروع.
    """
    if sprint.status != Sprint.Status.PLANNED:
        raise ValidationError("يمكن تفعيل السبرنت الموجود في حالة PLANNED فقط.")

    already_active = Sprint.objects.filter(
        project=sprint.project, status=Sprint.Status.ACTIVE
    ).exists()
    if already_active:
        raise ValidationError("يوجد سبرنت نشط بالفعل في هذا المشروع. يجب إنهاؤه أولاً.")

    sprint.status = Sprint.Status.ACTIVE
    sprint.save(update_fields=["status", "updated_at"])

    log_activity(
        project=sprint.project,
        actor=actor,
        action="sprint.started",
        metadata={"sprint_id": str(sprint.id), "sprint_name": sprint.name},
    )
    return sprint


@transaction.atomic
def complete_sprint(*, sprint, actor, move_unfinished_to_backlog=True):
    """
    إنهاء السبرنت النشط ونقل التذاكر غير المكتملة (غير DONE) إلى الـ Backlog تلقائياً.
    """
    if sprint.status != Sprint.Status.ACTIVE:
        raise ValidationError("يمكن إنهاء السبرنت النشط (ACTIVE) فقط.")

    unfinished_qs = sprint.issues.exclude(status=Issue.Status.DONE)
    moved_count = unfinished_qs.count()

    if move_unfinished_to_backlog and moved_count > 0:
        unfinished_qs.update(sprint=None, status=Issue.Status.BACKLOG)

    sprint.status = Sprint.Status.COMPLETED
    sprint.save(update_fields=["status", "updated_at"])

    log_activity(
        project=sprint.project,
        actor=actor,
        action="sprint.completed",
        metadata={
            "sprint_id": str(sprint.id),
            "sprint_name": sprint.name,
            "unfinished_moved_to_backlog": moved_count,
        },
    )
    return sprint


@transaction.atomic
def create_comment(*, issue, author, body):
    """إضافة تعليق على تذكرة وتسجيل الحدث في ActivityLog."""
    comment = Comment.objects.create(issue=issue, author=author, body=body)
    log_activity(
        project=issue.project,
        actor=author,
        issue=issue,
        action="comment.created",
        metadata={"code": issue.code, "comment_id": str(comment.id)},
    )
    return comment