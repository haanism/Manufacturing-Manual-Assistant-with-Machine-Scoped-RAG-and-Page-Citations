from rest_framework import serializers
from core.models import Machine, ManualDocument, DocumentChunk, QueryLog

class DocumentChunkSerializer(serializers.ModelSerializer):
    pdf_url = serializers.SerializerMethodField()

    class Meta:
        model = DocumentChunk
        fields = ['id', 'page_number', 'chunk_text', 'chunk_index', 'pdf_url']

    def get_pdf_url(self, obj):
        if obj.document and obj.document.pdf_file:
            return f"{obj.document.pdf_file.url}#page={obj.page_number}"
        return ''

class ManualDocumentSerializer(serializers.ModelSerializer):
    chunks_count = serializers.IntegerField(source='chunks.count', read_only=True)
    pdf_url = serializers.SerializerMethodField()

    class Meta:
        model = ManualDocument
        fields = ['id', 'document_id', 'title', 'revision', 'pdf_file', 'pdf_url', 'uploaded_at', 'chunks_count']

    def get_pdf_url(self, obj):
        return obj.pdf_file.url if obj.pdf_file else ''

class MachineSerializer(serializers.ModelSerializer):
    manuals = ManualDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = Machine
        fields = ['machine_id', 'name', 'model', 'description', 'created_at', 'manuals']

class QueryLogSerializer(serializers.ModelSerializer):
    engineer_username = serializers.CharField(source='engineer.username', read_only=True, default='Anonymous')
    machine_name = serializers.CharField(source='machine.name', read_only=True)

    class Meta:
        model = QueryLog
        fields = [
            'id', 'engineer', 'engineer_username', 'machine', 'machine_name',
            'question_text', 'answer_text', 'sources_json', 'status', 'timestamp'
        ]

class RAGQuerySerializer(serializers.Serializer):
    machine_id = serializers.CharField(max_length=50, required=True)
    question = serializers.CharField(required=True)

class ManualUploadSerializer(serializers.Serializer):
    machine_id = serializers.CharField(max_length=50, required=True)
    document_id = serializers.CharField(max_length=50, required=True)
    title = serializers.CharField(max_length=255, required=False, default="")
    revision = serializers.CharField(max_length=50, required=False, default="1.0")
    pdf_file = serializers.FileField(required=True)
