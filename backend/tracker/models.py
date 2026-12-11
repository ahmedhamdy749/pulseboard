import uuid
from django.conf import settings
from django.db import models
from django.db.models import Max, Q
from workspaces.models import Workspace


class Project(models.Model):
    """مشروع داخل مساحة العمل يحتوي على Sprints وتذاكر."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name="projects",
    )
    name = models.CharField(max_length=120)
    key = models.CharField(max_length=10)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_projects",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "projects"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "key"],
                name="unique_project_key_per_workspace",
            )
        ]

    def save(self, *args, **kwargs):
        self.key = self.key.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.key}] {self.name}"


class Sprint(models.Model):
    """دورة عمل زمنية (Sprint) لتجميع وتنفيذ مجموعة من التذاكر."""

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="sprints",
    )
    name = models.CharField(max_length=120)
    goal = models.TextField(blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PLANNED,
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sprints"
        ordering = ["-created_at"]
        constraints = [
            # قيد جزئي في PostgreSQL: سبرنت نشط واحد فقط لكل مشروع في نفس الوقت
            models.UniqueConstraint(
                fields=["project"],
                condition=Q(status="ACTIVE"),
                name="unique_active_sprint_per_project",
            )
        ]

    @property
    def workspace(self):
        return self.project.workspace

    def __str__(self):
        return f"{self.project.key} - {self.name} ({self.status})"


class Issue(models.Model):
    """تذكرة عمل (مهمة، خطأ برمجي، أو قصة مستخدم) على لوحة Kanban أو في Backlog."""

    class IssueType(models.TextChoices):
        TASK = "TASK", "Task"
        BUG = "BUG", "Bug"
        STORY = "STORY", "Story"
        EPIC = "EPIC", "Epic"

    class Status(models.TextChoices):
        BACKLOG = "BACKLOG", "Backlog"
        TODO = "TODO", "To Do"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        IN_REVIEW = "IN_REVIEW", "In Review"
        DONE = "DONE", "Done"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        URGENT = "URGENT", "Urgent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="issues",
    )
    sprint = models.ForeignKey(
        Sprint,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issues",
    )
    number = models.PositiveIntegerField(editable=False)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    issue_type = models.CharField(
        max_length=10,
        choices=IssueType.choices,
        default=IssueType.TASK,
    )
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.TODO,
        db_index=True,
    )
    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        db_index=True,
    )
    position = models.FloatField(default=0.0, db_index=True)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="reported_issues",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_issues",
    )
    story_points = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "issues"
        ordering = ["position", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "number"],
                name="unique_issue_number_per_project",
            )
        ]

    @property
    def workspace(self):
        return self.project.workspace

    @property
    def code(self):
        return f"{self.project.key}-{self.number}"

    def save(self, *args, **kwargs):
        if self._state.adding and not self.number:
            last_num = (
                Issue.objects.filter(project=self.project).aggregate(Max("number"))["number__max"]
                or 0
            )
            self.number = last_num + 1
        if self._state.adding and self.position == 0.0:
            last_pos = (
                Issue.objects.filter(project=self.project, status=self.status).aggregate(
                    Max("position")
                )["position__max"]
                or 0.0
            )
            self.position = last_pos + 1000.0
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code}: {self.title}"


class Comment(models.Model):
    """تعليق نقاشي على تذكرة."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issue = models.ForeignKey(
        Issue,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="issue_comments",
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "issue_comments"
        ordering = ["created_at"]

    @property
    def workspace(self):
        return self.issue.project.workspace

    def __str__(self):
        return f"Comment by {self.author.email} on {self.issue.code}"


class ActivityLog(models.Model):
    """سجل تدقيق ونشاط لحظي لكل الأحداث داخل المشروع ومساحة العمل."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name="activities",
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="activities",
    )
    issue = models.ForeignKey(
        Issue,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activities",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="activities",
    )
    action = models.CharField(max_length=60)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "activity_logs"
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.project.key}] {self.action}"
