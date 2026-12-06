import os
import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User, Group
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponseForbidden, JsonResponse
from django.views.decorators.http import require_POST
from core.models import Machine, ManualDocument, DocumentChunk, QueryLog
from core.permissions import (
    admin_required, supervisor_or_admin_required,
    get_user_role, is_admin, is_supervisor, is_engineer,
    ASSIGNABLE_ROLES, assign_user_role
)
from core.forms import UserRegistrationForm, RoleAssignmentForm
from ai_pipeline.ingestion import ingest_pdf_document

@login_required
def dashboard_view(request):
    """
    Main Factory Dashboard view for Layer Tech Industries.
    Dynamically renders controls and data based on user role (Administrator, Engineer, Supervisor).
    """
    role = get_user_role(request.user)
    machines = Machine.objects.prefetch_related('manuals').all()

    # Engineer / Personal history
    my_history = QueryLog.objects.filter(engineer=request.user).order_by('-timestamp')[:20]

    # Supervisor / Admin global logs
    supervisor_logs = None
    if role in ['Administrator', 'Supervisor']:
        status_filter = request.GET.get('status')
        machine_filter = request.GET.get('machine')
        logs_qs = QueryLog.objects.select_related('engineer', 'machine').order_by('-timestamp')
        if status_filter:
            logs_qs = logs_qs.filter(status=status_filter)
        if machine_filter:
            logs_qs = logs_qs.filter(machine_id=machine_filter)
        supervisor_logs = logs_qs[:50]

    # Administrator: Registered users list for role management
    admin_users = []
    if role == 'Administrator':
        for u in User.objects.all().prefetch_related('groups').order_by('username'):
            admin_users.append({
                'id': u.id,
                'username': u.username,
                'full_name': u.get_full_name() or u.username,
                'email': u.email or '—',
                'role': get_user_role(u),
                'is_current': u == request.user,
                'date_joined': u.date_joined,
                'last_login': u.last_login,
            })

    total_machines = machines.count()
    total_manuals = ManualDocument.objects.count()
    total_chunks = DocumentChunk.objects.count()
    total_queries = QueryLog.objects.count()
    unanswered_count = QueryLog.objects.filter(status='INSUFFICIENT_EVIDENCE').count()

    context = {
        'user_role': role,
        'is_admin': is_admin(request.user),
        'is_supervisor': is_supervisor(request.user),
        'is_engineer': is_engineer(request.user),
        'machines': machines,
        'my_history': my_history,
        'supervisor_logs': supervisor_logs,
        'admin_users': admin_users,
        'available_roles': ASSIGNABLE_ROLES,
        'total_machines': total_machines,
        'total_manuals': total_manuals,
        'total_chunks': total_chunks,
        'total_queries': total_queries,
        'unanswered_count': unanswered_count,
    }
    return render(request, 'dashboard.html', context)


def login_view(request):
    """Clean login view with 1-click role switcher demo buttons."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username} ({get_user_role(user)})")
            next_url = request.GET.get('next', 'dashboard')
            return redirect(next_url)
        else:
            messages.error(request, "Invalid username or password. Please try again.")

    return render(request, 'login.html')


def logout_view(request):
    """Logs the user out and redirects to login."""
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('login')


@admin_required
def manual_upload_view(request):
    """
    Dedicated view for uploading and indexing manuals using PyMuPDF.
    STRICT SERVER-SIDE RBAC: Engineers attempting to access this view receive a 403 Forbidden!
    """
    if request.method == 'POST':
        machine_id = request.POST.get('machine_id', '').strip()
        document_id = request.POST.get('document_id', '').strip()
        title = request.POST.get('title', '').strip()
        revision = request.POST.get('revision', '1.0').strip()
        pdf_file = request.FILES.get('pdf_file')

        if not machine_id or not document_id or not pdf_file:
            messages.error(request, "Machine ID, Document ID, and PDF file are required.")
            return redirect('dashboard')

        machine = get_object_or_404(Machine, machine_id=machine_id)
        if not title:
            title = f"{machine.model or machine.name} {document_id}"

        # Create or update manual record
        manual_doc, _ = ManualDocument.objects.get_or_create(
            machine=machine,
            document_id=document_id,
            defaults={
                'title': title,
                'revision': revision,
                'uploaded_by': request.user
            }
        )
        manual_doc.title = title
        manual_doc.revision = revision
        manual_doc.uploaded_by = request.user
        manual_doc.pdf_file = pdf_file
        manual_doc.save()

        # Ingest text page-by-page using PyMuPDF and generate embeddings
        try:
            chunks_created = ingest_pdf_document(manual_doc)
            messages.success(
                request,
                f"Manual '{document_id}' (Rev {revision}) successfully uploaded and indexed! "
                f"({chunks_created} pages indexed via PyMuPDF)"
            )
        except Exception as e:
            messages.error(request, f"PyMuPDF indexing failed: {e}")

        return redirect('dashboard')

    # GET request - return upload form template or redirect
    return redirect('dashboard')


@supervisor_or_admin_required
def supervisor_logs_view(request):
    """Dedicated audit view for Supervisors and Administrators."""
    status_filter = request.GET.get('status')
    machine_filter = request.GET.get('machine')
    logs_qs = QueryLog.objects.select_related('engineer', 'machine').order_by('-timestamp')
    if status_filter:
        logs_qs = logs_qs.filter(status=status_filter)
    if machine_filter:
        logs_qs = logs_qs.filter(machine_id=machine_filter)

    return render(request, 'supervisor_logs.html', {
        'logs': logs_qs[:100],
        'status_filter': status_filter,
        'machine_filter': machine_filter,
        'user_role': get_user_role(request.user),
    })


def register_view(request):
    """
    User registration view for new factory personnel.
    Automatically creates account, defaults to Engineer role,
    logs the user in, and redirects to dashboard.
    """
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request,
                f"Welcome to Layer Tech Industries, {user.first_name or user.username}! "
                f"Your account is registered with Engineer privileges."
            )
            return redirect('dashboard')
    else:
        form = UserRegistrationForm()

    return render(request, 'register.html', {'form': form})


@admin_required
def admin_roles_view(request):
    """
    Dedicated Administrative Role Management view.
    Lists all registered users and allows promoting or demoting roles.
    Strictly restricted server-side to users with Administrator privileges.
    """
    users = []
    for u in User.objects.all().prefetch_related('groups').order_by('username'):
        users.append({
            'id': u.id,
            'username': u.username,
            'full_name': u.get_full_name() or u.username,
            'email': u.email or '—',
            'role': get_user_role(u),
            'is_current': u == request.user,
            'is_superuser': u.is_superuser,
            'date_joined': u.date_joined,
            'last_login': u.last_login,
        })

    return render(request, 'admin_roles.html', {
        'users': users,
        'available_roles': ASSIGNABLE_ROLES,
        'user_role': get_user_role(request.user),
    })


@admin_required
@require_POST
def admin_assign_role_view(request):
    """
    Admin action to assign or change a user's role (Engineer, Supervisor, Administrator).
    Strictly restricted server-side to users with Administrator privileges.
    """
    user_id = request.POST.get('user_id')
    new_role = request.POST.get('role', '').strip()
    next_url = request.POST.get('next') or 'admin_roles'

    if not user_id or not new_role:
        messages.error(request, "User ID and new role are required.")
        return redirect(next_url)

    target_user = get_object_or_404(User, id=user_id)

    if new_role not in ASSIGNABLE_ROLES:
        messages.error(request, f"Invalid role '{new_role}'. Must be one of: {', '.join(ASSIGNABLE_ROLES)}.")
        return redirect(next_url)

    # Guard against accidental self-demotion from active session
    if target_user == request.user and new_role != 'Administrator':
        messages.warning(
            request,
            "Self-demotion prevented: You cannot remove Administrator privileges from your own active session."
        )
        return redirect(next_url)

    try:
        assign_user_role(target_user, new_role)
        messages.success(
            request,
            f"Successfully updated {target_user.username}'s role to '{new_role}'."
        )
    except Exception as e:
        messages.error(request, f"Failed to update role: {e}")

    return redirect(next_url)
