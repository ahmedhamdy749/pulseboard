# backend/workspaces/urls.py
from django.urls import path
from .views import (
    WorkspaceDetailView,
    WorkspaceListCreateView,
    WorkspaceMemberListAddView,
)

urlpatterns = [
    path("", WorkspaceListCreateView.as_view(), name="workspace-list-create"),
    path("<slug:slug>/", WorkspaceDetailView.as_view(), name="workspace-detail"),
    path(
        "<slug:slug>/members/",
        WorkspaceMemberListAddView.as_view(),
        name="workspace-members",
    ),
]