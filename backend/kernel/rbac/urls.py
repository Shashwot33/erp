from django.urls import path

from kernel.rbac import views

urlpatterns = [
    path("roles/", views.RoleList.as_view(), name="roles"),
    path("roles/<uuid:role_id>/", views.RoleDetail.as_view(), name="role-detail"),
    path(
        "users/<uuid:member_id>/roles/<uuid:role_id>/",
        views.RoleAssignment.as_view(),
        name="role-assignment",
    ),
]
