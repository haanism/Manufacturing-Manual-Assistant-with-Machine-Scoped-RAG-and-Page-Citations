import re
import logging
from django.utils import timezone
from core.models import Machine, ManualDocument, DocumentChunk, QueryLog
from ai_pipeline.genai_client import get_embedding, cosine_similarity, generate_answer

logger = logging.getLogger(__name__)

FALLBACK_MESSAGE = "The available manuals do not contain enough information."

SYSTEM_GROUNDING_INSTRUCTION = (
    "You are the Layer Tech Industries Manufacturing Manual Assistant. "
    "Your duty is to assist factory engineers with equipment operating procedures, inspection schedules, "
    "and troubleshooting diagnostics based strictly on the approved machine manuals provided in context.\n\n"
    "CRITICAL GROUNDING RULES:\n"
    "1. Answer ONLY using the facts explicitly stated in the provided manual excerpts below.\n"
    "2. If the excerpts do not contain the answer, or if information is missing or not provided (e.g. supplier "
    "contacts, prices, wiring schematics, tightening torques, unlisted alarm codes, or component lifetime predictions), "
    f"you MUST reply with the exact phrase: \"{FALLBACK_MESSAGE}\"\n"
    "3. Never guess, infer, or bring in outside general knowledge.\n"
    "4. For every claim, you MUST include a citation identifying the Document ID (or title), Revision, and exact Page Number, "
    "e.g., [Document: HP-OPS-01, Rev: 1.0, Page: 2].\n"
    "5. When an answer requires details from multiple manuals (such as an HP-200 operational limit and maintenance checks), "
    "cite all applicable documents and page numbers.\n"
    "6. Never cite or mention equipment from any other machine."
)


def retrieve_relevant_chunks(machine_id: str, question_text: str, top_k: int = 4):
    """
    Retrieves the most relevant DocumentChunk passages filtered strictly by machine_id.
    Ensures absolute machine isolation: no passages from other machines will ever be returned.
    """
    # STRICT FILTERING BY SELECTED MACHINE
    chunks_qs = DocumentChunk.objects.filter(document__machine_id=machine_id).select_related('document', 'document__machine')

    if not chunks_qs.exists():
        return []

    # Generate query embedding
    query_vec = get_embedding(question_text)
    q_lower = question_text.lower()
    terms = set(re.findall(r'\b[a-zA-Z0-9_\-]+\b', q_lower))

    scored_chunks = []
    for chunk in chunks_qs:
        similarity = 0.0
        if chunk.embedding and query_vec:
            similarity = cosine_similarity(query_vec, chunk.embedding)

        # Keyword booster for exact codes (e.g., E17, E08, AF-10, RF-20)
        chunk_text_lower = chunk.chunk_text.lower()
        exact_matches = sum(1 for term in terms if len(term) >= 3 and term in chunk_text_lower)
        keyword_score = min(exact_matches * 0.15, 0.45)

        total_score = similarity + keyword_score
        scored_chunks.append((total_score, chunk))

    # Rank descending by score
    scored_chunks.sort(key=lambda x: x[0], reverse=True)
    return [chunk for score, chunk in scored_chunks[:top_k]]


def execute_rag_pipeline(machine_id: str, question_text: str, user=None) -> dict:
    """
    Executes the full RAG pipeline:
    1. Filter & retrieve passages for machine_id.
    2. Format context with verifiable citations.
    3. Generate grounded response with strict guardrails.
    4. Enforce negative fallback if evidence is absent.
    5. Save auditable QueryLog.
    """
    # 1. Verify machine exists
    try:
        machine = Machine.objects.get(machine_id=machine_id)
    except Machine.DoesNotExist:
        return {
            'answer': f"Machine '{machine_id}' is not registered in the system.",
            'sources': [],
            'status': 'INSUFFICIENT_EVIDENCE',
            'machine_id': machine_id
        }

    # 2. Retrieve machine-isolated chunks
    relevant_chunks = retrieve_relevant_chunks(machine_id, question_text, top_k=4)

    if not relevant_chunks:
        # No chunks found for this machine
        answer = FALLBACK_MESSAGE
        status = 'INSUFFICIENT_EVIDENCE'
        sources = []
        QueryLog.objects.create(
            engineer=user if user and user.is_authenticated else None,
            machine=machine,
            question_text=question_text,
            answer_text=answer,
            sources_json=[],
            status=status
        )
        return {
            'answer': answer,
            'sources': [],
            'status': status,
            'machine_id': machine_id
        }

    # 3. Assemble Grounding Context
    context_blocks = []
    sources = []

    for chunk in relevant_chunks:
        doc = chunk.document
        pdf_url = doc.pdf_file.url if doc.pdf_file else ""
        source_meta = {
            'document_id': doc.document_id,
            'title': doc.title,
            'revision': doc.revision,
            'page_number': chunk.page_number,
            'pdf_url': f"{pdf_url}#page={chunk.page_number}" if pdf_url else "",
            'excerpt': chunk.chunk_text[:300] + ("..." if len(chunk.chunk_text) > 300 else "")
        }
        sources.append(source_meta)

        context_blocks.append(
            f"--- START MANUAL EXCERPT ---\n"
            f"Document ID: {doc.document_id}\n"
            f"Title: {doc.title}\n"
            f"Revision: {doc.revision}\n"
            f"PDF Page Number: {chunk.page_number}\n"
            f"Content:\n{chunk.chunk_text}\n"
            f"--- END MANUAL EXCERPT ---"
        )

    context_str = "\n\n".join(context_blocks)

    user_prompt = (
        f"Selected Machine: {machine.machine_id} ({machine.name})\n\n"
        f"Available Manual Excerpts:\n{context_str}\n\n"
        f"Engineer's Question: {question_text}\n\n"
        "Instructions: Based ONLY on the manual excerpts above, provide a clear, technical, grounded answer. "
        "Cite the Document ID, revision, and page number for each point. "
        f"If the information is not in the excerpts, respond ONLY with: \"{FALLBACK_MESSAGE}\""
    )

    # 4. Generate grounded LLM response
    raw_answer = generate_answer(user_prompt, system_instruction=SYSTEM_GROUNDING_INSTRUCTION)

    # 5. Guardrail Verification & Status Classification
    clean_answer = raw_answer.strip()

    # Check for insufficient evidence markers
    insufficient_signals = [
        FALLBACK_MESSAGE.lower(),
        "do not contain enough information",
        "does not contain enough information",
        "no information",
        "not mentioned in the provided",
        "not provided in the manual",
    ]

    is_insufficient = any(sig in clean_answer.lower() for sig in insufficient_signals)

    if is_insufficient:
        clean_answer = FALLBACK_MESSAGE
        status = 'INSUFFICIENT_EVIDENCE'
        # Filter sources to empty or keep minimal for audit
        filtered_sources = []
    else:
        status = 'ANSWERED'
        filtered_sources = sources

    # 6. Persist auditable QueryLog
    QueryLog.objects.create(
        engineer=user if user and user.is_authenticated else None,
        machine=machine,
        question_text=question_text,
        answer_text=clean_answer,
        sources_json=filtered_sources,
        status=status
    )

    return {
        'answer': clean_answer,
        'sources': filtered_sources,
        'status': status,
        'machine_id': machine_id
    }
