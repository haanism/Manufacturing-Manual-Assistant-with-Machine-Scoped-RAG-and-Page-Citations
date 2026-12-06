from django.contrib import admin
from core.models import Machine, ManualDocument, DocumentChunk, QueryLog

@admin.register(Machine)
class MachineAdmin(admin.ModelAdmin):
    list_display = ('machine_id', 'name', 'model', 'created_at')
    search_fields = ('machine_id', 'name', 'model')

@admin.register(ManualDocument)
class ManualDocumentAdmin(admin.ModelAdmin):
    list_display = ('document_id', 'title', 'machine', 'revision', 'uploaded_at', 'uploaded_by')
    list_filter = ('machine', 'revision')
    search_fields = ('document_id', 'title', 'machine__name')

@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = ('document', 'page_number', 'chunk_index', 'created_at')
    list_filter = ('document__machine', 'document', 'page_number')
    search_fields = ('chunk_text', 'document__document_id')

@admin.register(QueryLog)
class QueryLogAdmin(admin.ModelAdmin):
    list_display = ('status', 'machine', 'engineer', 'question_text_short', 'timestamp')
    list_filter = ('status', 'machine', 'timestamp')
    search_fields = ('question_text', 'answer_text', 'machine__machine_id')
    readonly_fields = ('timestamp',)

    def question_text_short(self, obj):
        return obj.question_text[:60]
    question_text_short.short_description = 'Question'
