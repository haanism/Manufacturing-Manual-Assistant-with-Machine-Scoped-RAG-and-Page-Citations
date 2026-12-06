from functools import wraps
from django.http import HttpResponseForbidden, JsonResponse
from django.contrib.auth.models import Group
from rest_framework import permissions

ASSIGNABLE_ROLES = ['Administrator', 'Supervisor', 'Engineer']

def is_admin(user):
    """Check if the user has Administrator role or is superuser."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.groups.filter(name='Administrator').exists()

def is_supervisor(user):
    """Check if the user has Supervisor role."""
    if not user or not user.is_authenticated:
        return False
    return user.groups.filter(name='Supervisor').exists()

def is_engineer(user):
    """Check if the user has Engineer role."""
    if not user or not user.is_authenticated:
        return False
    return user.groups.filter(name='Engineer').exists()

def get_user_role(user):
    """Determine highest primary role of user."""
    if not user or not user.is_authenticated:
        return 'Anonymous'
    if is_admin(user):
        return 'Administrator'
    if is_supervisor(user):
        return 'Supervisor'
    if is_engineer(user):
        return 'Engineer'
    return 'User'

def assign_user_role(user, new_role):
    """
    Assign a primary role to a user by updating Django Groups and staff status.
    Cleans up conflicting role groups and assigns the new role.
    """
    if new_role not in ASSIGNABLE_ROLES:
        raise ValueError(f"Invalid role: {new_role}. Must be one of {ASSIGNABLE_ROLES}")

    # Ensure all groups exist in database
    for r in ASSIGNABLE_ROLES:
        Group.objects.get_or_create(name=r)

    # Remove all role groups
    for r in ASSIGNABLE_ROLES:
        grp = Group.objects.get(name=r)
        user.groups.remove(grp)

    # Assign new role group
    target_grp = Group.objects.get(name=new_role)
    user.groups.add(target_grp)

    # If Administrator, ensure staff status
    if new_role == 'Administrator':
        user.is_staff = True
    elif not user.is_superuser:
        user.is_staff = False
    user.save()
    return user

# View Decorators
def admin_required(view_func):
    """
    Decorator for views that strictly require Administrator privileges.
    Engineers and unauthorized users will receive a 403 Forbidden.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.path.startswith('/api/'):
                return JsonResponse({'error': 'Authentication required'}, status=401)
            from django.shortcuts import redirect
            return redirect('login')
        if not is_admin(request.user):
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.path.startswith('/api/'):
                return JsonResponse({'error': '403 Forbidden: Administrator privileges required.'}, status=403)
            return HttpResponseForbidden("<h1>403 Forbidden</h1><p>Access denied: Only Administrators are permitted to access this resource.</p>")
        return view_func(request, *args, **kwargs)
    return _wrapped_view

def supervisor_or_admin_required(view_func):
    """Decorator for views that require Supervisor or Admin role (e.g. audit logs)."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            from django.shortcuts import redirect
            return redirect('login')
        if not (is_admin(request.user) or is_supervisor(request.user)):
            return HttpResponseForbidden("<h1>403 Forbidden</h1><p>Access denied: Supervisor or Administrator privilege required.</p>")
        return view_func(request, *args, **kwargs)
    return _wrapped_view

# DRF Permission Classes
class IsAdminRole(permissions.BasePermission):
    """
    DRF permission class: Strictly allow Administrators.
    Returns 403 Forbidden for Engineers and others.
    """
    message = "403 Forbidden: Only Administrators have permission to perform this action."

    def has_permission(self, request, view):
        return bool(request.user and is_admin(request.user))

class IsSupervisorOrAdmin(permissions.BasePermission):
    """DRF permission class: Allow Supervisors or Administrators."""
    message = "403 Forbidden: Supervisor or Administrator privileges required."

    def has_permission(self, request, view):
        return bool(request.user and (is_admin(request.user) or is_supervisor(request.user)))

class IsEngineerOrAdmin(permissions.BasePermission):
    """DRF permission class: Allow Engineers or Administrators."""
    message = "403 Forbidden: Engineer or Administrator privileges required."

    def has_permission(self, request, view):
        return bool(request.user and (is_engineer(request.user) or is_admin(request.user)))
