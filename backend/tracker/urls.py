from django.urls import path
from .views import (
    IssueCommentListCreateView,
    IssueDetailView,
    IssueListCreateView,
    ProjectActivityListView,
    ProjectDetailView,
    ProjectListCreateView,
    SprintCompleteView,
    SprintListCreateView,
    SprintStartView,
)

urlpatterns = [
    # Projects
    path(
        "workspaces/<slug:workspace_slug>/projects/",
        ProjectListCreateView.as_view(),
        name="project-list-create",
    ),
    path(
        "projects/<uuid:project_id>/",
        ProjectDetailView.as_view(),
        name="project-detail",
    ),
    # Sprints
    path(
        "projects/<uuid:project_id>/sprints/",
        SprintListCreateView.as_view(),
        name="sprint-list-create",
    ),
    path(
        "sprints/<uuid:sprint_id>/start/",
        SprintStartView.as_view(),
        name="sprint-start",
    ),
    path(
        "sprints/<uuid:sprint_id>/complete/",
        SprintCompleteView.as_view(),
        name="sprint-complete",
    ),
    # Issues
    path(
        "projects/<uuid:project_id>/issues/",
        IssueListCreateView.as_view(),
        name="issue-list-create",
    ),
    path(
        "issues/<uuid:issue_id>/",
        IssueDetailView.as_view(),
        name="issue-detail",
    ),
    # Comments & Activity Log
    path(
        "issues/<uuid:issue_id>/comments/",
        IssueCommentListCreateView.as_view(),
        name="issue-comments",
    ),
    path(
        "projects/<uuid:project_id>/activities/",
        ProjectActivityListView.as_view(),
        name="project-activities",
    ),
]