from django.urls import path
from core.views import (
    dashboard_view, login_view, logout_view, register_view,
    manual_upload_view, supervisor_logs_view,
    admin_roles_view, admin_assign_role_view
)
from core.api_views import (
    MachineListAPIView, RAGQueryAPIView, ManualUploadAPIView,
    QueryLogListAPIView, UserHistoryAPIView,
    AdminUserListAPIView, AdminAssignRoleAPIView
)

urlpatterns = [
    # UI Views
    path('', dashboard_view, name='dashboard'),
    path('login/', login_view, name='login'),
    path('logout/', logout_view, name='logout'),
    path('register/', register_view, name='register'),
    path('signup/', register_view, name='signup'),
    path('personnel/roles/', admin_roles_view, name='admin_roles'),
    path('personnel/roles/assign/', admin_assign_role_view, name='admin_assign_role'),
    path('manuals/upload/', manual_upload_view, name='manual_upload'),
    path('supervisor/logs/', supervisor_logs_view, name='supervisor_logs'),

    # REST APIs
    path('api/machines/', MachineListAPIView.as_view(), name='api_machines'),
    path('api/rag/query/', RAGQueryAPIView.as_view(), name='api_rag_query'),
    path('api/manuals/upload/', ManualUploadAPIView.as_view(), name='api_manual_upload'),
    path('api/logs/', QueryLogListAPIView.as_view(), name='api_logs'),
    path('api/history/', UserHistoryAPIView.as_view(), name='api_history'),
    path('api/personnel/users/', AdminUserListAPIView.as_view(), name='api_admin_users'),
    path('api/personnel/roles/assign/', AdminAssignRoleAPIView.as_view(), name='api_admin_assign_role'),
]
