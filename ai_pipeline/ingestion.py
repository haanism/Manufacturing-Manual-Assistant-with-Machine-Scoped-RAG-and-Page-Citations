import os
import csv
import logging
from pathlib import Path
import fitz  # PyMuPDF
from django.conf import settings
from django.core.files import File
from core.models import Machine, ManualDocument, DocumentChunk
from ai_pipeline.genai_client import get_embedding

logger = logging.getLogger(__name__)

def ingest_pdf_document(manual_doc: ManualDocument, pdf_path: str = None) -> int:
    """
    Extracts text page-by-page from a ManualDocument's PDF file using PyMuPDF (fitz),
    generates vector embeddings for each page (retaining exact 1-based page numbers),
    and persists DocumentChunk instances.

    Returns the count of created chunks.
    """
    file_path = pdf_path
    if not file_path:
        if manual_doc.pdf_file and hasattr(manual_doc.pdf_file, 'path'):
            file_path = manual_doc.pdf_file.path
        elif manual_doc.pdf_file:
            file_path = os.path.join(settings.MEDIA_ROOT, manual_doc.pdf_file.name)

    if not file_path or not os.path.exists(file_path):
        raise FileNotFoundError(f"PDF file not found at: {file_path}")

    # Open PDF using PyMuPDF (fitz)
    doc = fitz.open(file_path)
    logger.info(f"Ingesting '{manual_doc.title}' ({len(doc)} pages) from {file_path}")

    # Clear prior chunks for this document if re-ingesting
    manual_doc.chunks.all().delete()

    created_chunks = 0
    for page_idx in range(len(doc)):
        page = doc[page_idx]
        # Exact 1-based page number matching physical and manual indices
        page_number = page_idx + 1
        page_text = page.get_text("text").strip()

        if not page_text:
            continue

        # Generate embedding vector using text-embedding-004 / fallback
        embedding_vec = get_embedding(page_text)

        DocumentChunk.objects.create(
            document=manual_doc,
            chunk_text=page_text,
            page_number=page_number,
            embedding=embedding_vec,
            chunk_index=0
        )
        created_chunks += 1
        logger.info(f"Ingested {manual_doc.document_id} page {page_number}: {len(page_text)} chars")

    doc.close()
    return created_chunks


def ingest_from_index_csv(csv_path: str = None, manuals_dir: str = None):
    """
    Reads machine_manual_index.csv, creates Machine and ManualDocument records,
    copies PDFs into media/manuals/, and runs PyMuPDF page-by-page ingestion.
    """
    base_dir = settings.BASE_DIR
    if not csv_path:
        csv_candidates = [
            base_dir / "machine_manual_index.csv",
            base_dir / "Manuals" / "machine_manual_index.csv",
            Path(r"F:\Round 1 MRIT\machine_manual_index.csv"),
        ]
        for candidate in csv_candidates:
            if candidate.exists():
                csv_path = str(candidate)
                break

    if not manuals_dir:
        manual_candidates = [
            base_dir / "Manuals",
            Path(r"F:\Round 1 MRIT\Manuals"),
        ]
        for candidate in manual_candidates:
            if candidate.exists():
                manuals_dir = str(candidate)
                break

    if not csv_path or not os.path.exists(csv_path):
        raise FileNotFoundError(f"Index CSV not found at {csv_path}")

    logger.info(f"Using index CSV: {csv_path}")
    logger.info(f"Using manuals directory: {manuals_dir}")

    results = []
    with open(csv_path, mode='r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            machine_id = row['machine_id'].strip()
            model = row['model'].strip()
            machine_name = row['machine_name'].strip()
            document_id = row['document_id'].strip()
            revision = row['revision'].strip()
            pdf_filename = row['pdf_filename'].strip()

            # 1. Register Machine
            machine, _ = Machine.objects.get_or_update_or_create = Machine.objects.get_or_create(
                machine_id=machine_id,
                defaults={
                    'name': machine_name,
                    'model': model,
                    'description': f"{machine_name} - Model {model}"
                }
            )

            # 2. Locate PDF File
            source_pdf = os.path.join(manuals_dir, pdf_filename)
            if not os.path.exists(source_pdf):
                source_pdf = os.path.join(str(base_dir), "Manuals", pdf_filename)

            if not os.path.exists(source_pdf):
                logger.error(f"Cannot find source PDF {pdf_filename} at {source_pdf}")
                continue

            # Ensure media/manuals directory exists
            target_media_dir = os.path.join(settings.MEDIA_ROOT, 'manuals')
            os.makedirs(target_media_dir, exist_ok=True)

            # Create or update ManualDocument
            manual_doc, created = ManualDocument.objects.get_or_create(
                document_id=document_id,
                machine=machine,
                defaults={
                    'title': f"{model} {document_id} Manual",
                    'revision': revision,
                }
            )
            manual_doc.revision = revision
            manual_doc.title = f"{model} ({document_id})"

            with open(source_pdf, 'rb') as pdf_file_obj:
                manual_doc.pdf_file.save(pdf_filename, File(pdf_file_obj), save=True)

            # 3. Extract text page-by-page using PyMuPDF and embed
            chunks_count = ingest_pdf_document(manual_doc, source_pdf)
            results.append({
                'machine_id': machine_id,
                'document_id': document_id,
                'revision': revision,
                'pdf_filename': pdf_filename,
                'chunks_count': chunks_count
            })

    return results
