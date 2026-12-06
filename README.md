# Layer Tech Industries — Manufacturing Manual Assistant (RAG Engine)

A high-performance web application designed for factory engineering teams to query machinery manuals with strict role-based access control (RBAC), machine-isolated vector retrieval, and verifiable page-level citations. Built for the hackathon using Python, Django, PyMuPDF, and the Google GenAI SDK (`gemini-2.5-flash` / flash fallback & `text-embedding-004` / `gemini-embedding-001`).

---

## 🚀 Core Specifications & Architecture

### 1. Database Models (`core/models.py`)
- **`Machine`**: Primary key `machine_id` (e.g., `M-HP200`, `M-AC90`), `name`, `model`, `description`, `created_at`.
- **`ManualDocument`**: Linked via foreign key to `Machine`, `document_id` (`HP-OPS-01`, `HP-MNT-01`, `AC-OM-01`), `title`, `revision` (`1.0`), `pdf_file` (FileField stored in `media/manuals/`), and `uploaded_at`.
- **`DocumentChunk`**: Linked via foreign key to `ManualDocument`, `chunk_text`, `page_number` (1-based exact PDF page index matching printed manuals), `embedding` vector (dense JSON list of floats), and `chunk_index`.
- **`QueryLog`**: Foreign key to `User` (engineer), foreign key to `Machine`, `question_text`, `answer_text`, `sources_json` (verifiable citations), `status` (`ANSWERED` or `INSUFFICIENT_EVIDENCE`), and `timestamp`.

### 2. Role-Based Access Control (RBAC) (`core/permissions.py`)
Configured Django groups and server-side authorization:
- **`Administrator`** (`admin` / `admin123`): Authorized to register machinery, upload manual PDFs, trigger PyMuPDF indexing, and view all system logs.
- **`Engineer`** (`engineer` / `engineer123`): Authorized to select equipment, submit RAG queries, view answers with exact page citations, open the cited PDF page in the viewer, and access personal query history.
  - **Strict Server-Side Enforcement**: Engineers attempting to access manual upload views or POST to `/manuals/upload/` or `/api/manuals/upload/` are **strictly blocked with HTTP 403 Forbidden**.
- **`Supervisor`** (`supervisor` / `supervisor123`): Read-only global audit access to review all queries, monitor unanswered questions, and filter by machine and status.

### 3. PyMuPDF Ingestion Engine (`ai_pipeline/ingestion.py`)
- Reads the supplied PDFs under `Manuals/` using **PyMuPDF** (`fitz`).
- Extracts text page-by-page retaining the exact 1-based PDF page numbers (`page_number = page.number + 1`), directly matching physical and printed page citations.
- Generates dense vector embeddings using Google GenAI SDK (`text-embedding-004` / `gemini-embedding-001`) and persists them to `DocumentChunk`.
- CLI Management Command: `python manage.py ingest_manuals`

### 4. Machine-Isolated RAG Pipeline & Guardrails (`ai_pipeline/rag_engine.py`)
- **Strict Machine Isolation**: Retrieval searches are strictly filtered by the selected `machine_id` before ranking. Chunks from other machines are completely excluded (e.g., `M-HP200` queries cover both HP-200 manuals; `M-AC90` queries remain 100% isolated).
- **Grounded LLM Prompting**: Prompts Google GenAI (`gemini-2.5-flash` / flash fallback) with strict grounding instructions and system guardrails.
- **Exact Verifiable Citations**: Returns exact Document ID, revision, and 1-based page numbers for each factual claim.
- **Negative Constraint Fallback**: If supporting evidence is missing or outside the manuals (such as replacement prices, wiring schematics, torque specifications, or general knowledge), the system outputs:
  > *"The available manuals do not contain enough information."*
  and logs the query with status `INSUFFICIENT_EVIDENCE`.

---

## 🛠️ Tech Stack
- **Backend:** Python 3.10+, Django 6.1+, Django REST Framework (DRF)
- **Database:** SQLite (default) / PostgreSQL
- **PDF Extraction:** PyMuPDF (`fitz` 2.0)
- **AI / Embeddings:** Google GenAI SDK (`google-genai` 2.34+)
- **Frontend:** HTML5, Tailwind CSS, FontAwesome, JavaScript (Interactive Factory Dashboard UI)

---

## 🏁 Quickstart Guide

### 1. Environment Setup
```bash
# Activate virtual environment or use existing Python environment
pip install pymupdf google-genai django djangorestframework
```

### 2. Configure Database & Seed Roles
```bash
python manage.py migrate
python manage.py setup_roles
```
*Preconfigured test credentials:*
- **Administrator:** `admin` / `admin123`
- **Engineer:** `engineer` / `engineer123`
- **Supervisor:** `supervisor` / `supervisor123`

### 3. Ingest Manuals with PyMuPDF
```bash
python manage.py ingest_manuals
```
*Indexes all 3 PDF manuals page-by-page with 1-based numbering and embeddings.*

### 4. Run Automated Test Suite
```bash
python manage.py test
```
*Runs all 6 automated tests including the two mandatory checks:*
1. Engineer users are blocked with HTTP 403 Forbidden on upload endpoints.
2. Retrieval strictly isolates machine corpus (M-HP200 excludes M-AC90 and vice versa).

### 5. Launch Development Server
```bash
python manage.py runserver 127.0.0.1:8000
```
Visit `http://127.0.0.1:8000/` in your browser.

---

## 🧪 Demonstration Checklist (Judge Walkthrough)

1. **Ask a supported question and open cited page:**
   - Log in as `engineer` (`engineer123`).
   - Select `M-AC90`.
   - Ask: *"What does E17 mean?"*
   - Answer confirms: *"High discharge temperature"* citing `[Document: AC-OM-01, Rev: 1.0, Page: 2]`.
   - Click **"Open Cited Page 2"** to view the PDF page in the modal viewer.

2. **Ask a multi-manual question (HP-200):**
   - Select `M-HP200`.
   - Ask: *"What is the E17 trigger condition and what are the initial maintenance checks?"*
   - System synthesizes the E17 pressure trigger from `HP-OPS-01` Page 2 and the inspection checks from `HP-MNT-01` Page 3. Both documents and pages are cited!

3. **Machine Isolation Check (Cross-Machine Isolation):**
   - While `M-HP200` is selected, ask: *"How often is the AF-10 filter checked?"*
   - Because `AF-10` belongs to `M-AC90` and the selected machine is `M-HP200`, the system outputs:
     *"The available manuals do not contain enough information."* (Status: `INSUFFICIENT_EVIDENCE`).

4. **Negative Constraint Check (Missing Information):**
   - Select `M-HP200`.
   - Ask: *"What is the replacement price for the hydraulic pump?"*
   - The system recognizes this information is omitted and outputs:
     *"The available manuals do not contain enough information."* (Status: `INSUFFICIENT_EVIDENCE`).

5. **Attempt Upload as Engineer (403 Forbidden):**
   - As `engineer`, click **"Attempt Manual Upload (Verify 403)"**.
   - An alert dialog pops up verifying server-side denial with `HTTP 403 Forbidden`.
   - Log in as `admin` (`admin123`) to view the fully unlocked manual uploader.

6. **Supervisor Audit Log:**
   - Log in as `supervisor` (`supervisor123`).
   - Open **"Full Audit Ledger"** to review all logged queries, timestamps, engineer badges, and filter by `ANSWERED` vs `INSUFFICIENT_EVIDENCE`.

---

## 🔌 REST API Reference

| Method | Endpoint | Permission | Description |
|---|---|---|---|
| `POST` | `/api/rag/query/` | Authenticated | Query RAG assistant for a selected `machine_id` |
| `GET` | `/api/machines/` | Authenticated | List all registered machines and indexed manuals |
| `POST` | `/api/manuals/upload/` | **Administrator Only** | Upload PDF and run PyMuPDF extraction (403 for Engineers) |
| `GET` | `/api/logs/` | Authenticated | List query audit logs (filtered for Engineers; global for Supervisors/Admins) |
| `GET` | `/api/history/` | Authenticated | View authenticated user's personal query history |
