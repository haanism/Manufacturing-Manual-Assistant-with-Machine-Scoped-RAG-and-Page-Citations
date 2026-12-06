from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework.parsers import MultiPartParser, FormParser
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from core.models import Machine, ManualDocument, QueryLog
from core.serializers import (
    MachineSerializer, ManualDocumentSerializer,
    QueryLogSerializer, RAGQuerySerializer, ManualUploadSerializer
)
from core.permissions import (
    IsAdminRole, IsSupervisorOrAdmin, is_admin, is_supervisor,
    get_user_role, assign_user_role, ASSIGNABLE_ROLES
)
from ai_pipeline.rag_engine import execute_rag_pipeline
from ai_pipeline.ingestion import ingest_pdf_document

class MachineListAPIView(APIView):
    """List all registered manufacturing machines."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        machines = Machine.objects.prefetch_related('manuals').all()
        serializer = MachineSerializer(machines, many=True)
        return Response(serializer.data)


class RAGQueryAPIView(APIView):
    """
    RAG Assistant Query Endpoint.
    Strictly isolates vector retrieval to the specified machine_id.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = RAGQuerySerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        machine_id = serializer.validated_data['machine_id']
        question = serializer.validated_data['question']

        # Execute grounded RAG pipeline
        result = execute_rag_pipeline(machine_id=machine_id, question_text=question, user=request.user)
        return Response(result, status=status.HTTP_200_OK)


class ManualUploadAPIView(APIView):
    """
    Manual Document Upload Endpoint.
    STRICT SERVER-SIDE RBAC: Non-Administrators (including Engineers) receive a 403 Forbidden!
    """
    permission_classes = [IsAdminRole]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        serializer = ManualUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        machine_id = serializer.validated_data['machine_id']
        document_id = serializer.validated_data['document_id']
        title = serializer.validated_data.get('title')
        revision = serializer.validated_data.get('revision', '1.0')
        pdf_file = serializer.validated_data['pdf_file']

        try:
            machine = Machine.objects.get(machine_id=machine_id)
        except Machine.DoesNotExist:
            return Response({'error': f"Machine '{machine_id}' does not exist."}, status=status.HTTP_404_NOT_FOUND)

        if not title:
            title = f"{machine.model or machine.name} {document_id}"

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

        # Ingest with PyMuPDF
        chunks_count = ingest_pdf_document(manual_doc)

        return Response({
            'message': f"Manual '{document_id}' successfully uploaded and indexed with PyMuPDF.",
            'document_id': manual_doc.document_id,
            'revision': manual_doc.revision,
            'pages_indexed': chunks_count
        }, status=status.HTTP_201_CREATED)


class QueryLogListAPIView(APIView):
    """
    Audit log list endpoint.
    Supervisors & Admins view all queries; Engineers view their own queries.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        logs_qs = QueryLog.objects.select_related('engineer', 'machine').order_by('-timestamp')

        if not (is_admin(user) or is_supervisor(user)):
            # Engineers only see their own history
            logs_qs = logs_qs.filter(engineer=user)
        else:
            # Apply filters
            status_param = request.query_params.get('status')
            machine_param = request.query_params.get('machine_id')
            if status_param:
                logs_qs = logs_qs.filter(status=status_param)
            if machine_param:
                logs_qs = logs_qs.filter(machine_id=machine_param)

        serializer = QueryLogSerializer(logs_qs[:100], many=True)
        return Response(serializer.data)


class UserHistoryAPIView(APIView):
    """Returns the authenticated user's personal query history."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        logs = QueryLog.objects.filter(engineer=request.user).order_by('-timestamp')[:50]
        serializer = QueryLogSerializer(logs, many=True)
        return Response(serializer.data)


class AdminUserListAPIView(APIView):
    """
    List all registered users with their active roles.
    STRICT SERVER-SIDE RBAC: Restricted exclusively to Administrators.
    """
    permission_classes = [IsAdminRole]

    def get(self, request):
        users_data = []
        for u in User.objects.all().prefetch_related('groups').order_by('username'):
            users_data.append({
                'id': u.id,
                'username': u.username,
                'full_name': u.get_full_name() or u.username,
                'email': u.email,
                'role': get_user_role(u),
                'is_active': u.is_active,
                'date_joined': u.date_joined,
                'last_login': u.last_login,
            })
        return Response({
            'users': users_data,
            'available_roles': ASSIGNABLE_ROLES,
        }, status=status.HTTP_200_OK)


class AdminAssignRoleAPIView(APIView):
    """
    Assign a role to a registered user.
    STRICT SERVER-SIDE RBAC: Restricted exclusively to Administrators.
    """
    permission_classes = [IsAdminRole]

    def post(self, request):
        user_id = request.data.get('user_id')
        role = request.data.get('role', '').strip()

        if not user_id or not role:
            return Response(
                {'error': 'Both user_id and role parameters are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        target_user = get_object_or_404(User, id=user_id)

        if role not in ASSIGNABLE_ROLES:
            return Response(
                {'error': f"Invalid role '{role}'. Must be one of: {ASSIGNABLE_ROLES}."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if target_user == request.user and role != 'Administrator':
            return Response(
                {'error': 'You cannot remove Administrator privileges from your own active session.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        assign_user_role(target_user, role)

        return Response({
            'message': f"User '{target_user.username}' successfully updated to role '{role}'.",
            'user_id': target_user.id,
            'username': target_user.username,
            'role': get_user_role(target_user),
        }, status=status.HTTP_200_OK)
