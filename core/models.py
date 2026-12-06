from django.db import models
from django.contrib.auth.models import User

class Machine(models.Model):
    """
    Represents a manufacturing machine in the facility (e.g., M-HP200, M-AC90).
    """
    machine_id = models.CharField(max_length=50, primary_key=True, help_text="Unique Machine ID (e.g., M-HP200, M-AC90)")
    name = models.CharField(max_length=200, help_text="Human-readable machine name (e.g., Hydraulic forming press)")
    model = models.CharField(max_length=100, blank=True, default="", help_text="Model designation (e.g., HP-200, AC-90)")
    description = models.TextField(blank=True, default="", help_text="Description or purpose of machine")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['machine_id']
        verbose_name = 'Machine'
        verbose_name_plural = 'Machines'

    def __str__(self):
        return f"{self.machine_id} - {self.name} ({self.model})"


class ManualDocument(models.Model):
    """
    Represents an indexed technical manual PDF file associated with a specific machine.
    """
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name='manuals')
    document_id = models.CharField(max_length=50, help_text="Document ID (e.g., HP-OPS-01, HP-MNT-01, AC-OM-01)")
    title = models.CharField(max_length=255, help_text="Full manual title")
    revision = models.CharField(max_length=50, default="1.0", help_text="Document revision number (e.g., 1.0)")
    pdf_file = models.FileField(upload_to='manuals/', help_text="Uploaded PDF document file")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='uploaded_manuals')

    class Meta:
        ordering = ['document_id', 'revision']
        verbose_name = 'Manual Document'
        verbose_name_plural = 'Manual Documents'

    def __str__(self):
        return f"{self.document_id} (Rev {self.revision}) - {self.title} [{self.machine_id}]"


class DocumentChunk(models.Model):
    """
    Passages or pages extracted from a manual with 1-based page numbers and vector embeddings.
    """
    document = models.ForeignKey(ManualDocument, on_delete=models.CASCADE, related_name='chunks')
    chunk_text = models.TextField(help_text="Extracted text passage from the PDF page")
    page_number = models.IntegerField(help_text="1-based PDF page number matching printed manual page")
    embedding = models.JSONField(null=True, blank=True, help_text="Vector embedding list of floats")
    chunk_index = models.IntegerField(default=0, help_text="Sequential chunk index within document/page")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['document', 'page_number', 'chunk_index']
        verbose_name = 'Document Chunk'
        verbose_name_plural = 'Document Chunks'

    def __str__(self):
        return f"{self.document.document_id} [p.{self.page_number}#{self.chunk_index}]"


class QueryLog(models.Model):
    """
    Auditable log of all maintenance queries, generated answers, citations, and status.
    """
    STATUS_CHOICES = [
        ('ANSWERED', 'Answered'),
        ('INSUFFICIENT_EVIDENCE', 'Insufficient Evidence'),
    ]

    engineer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='query_logs')
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name='query_logs')
    question_text = models.TextField(help_text="Question submitted by engineer")
    answer_text = models.TextField(help_text="Generated grounded answer or fallback message")
    sources_json = models.JSONField(default=list, help_text="List of source citations used in the answer")
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default='ANSWERED')
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name = 'Query Log'
        verbose_name_plural = 'Query Logs'

    def __str__(self):
        return f"[{self.status}] {self.machine_id} - {self.question_text[:40]}... ({self.timestamp:%Y-%m-%d %H:%M})"
