# Layer Tech Industries — Manufacturing Manual Assistant (RAG Engine)

A high-performance web application designed for engineering teams to query machinery manuals with strict role-based access control, machine-isolated vector retrieval, and verifiable page-level citations. Built for the hackathon using Python, Django, PyMuPDF, and Google GenAI (`gemini-2.5-flash` & `text-embedding-004`).

---

## 🚀 Core Features & Architecture

1. **Role-Based Access Control (RBAC):**
   - **Administrator:** Secure manual uploads, machine registration, and revision control. (Engineers are strictly blocked with a 403 response).
   - **Engineer:** Selects a specific machine, submits maintenance queries, views grounded answers with direct citations, and accesses past query history.
   - **Supervisor:** Read-only global view of all system query logs to monitor unresolved questions and activity.
   
2. **Machine-Isolated RAG Pipeline:**
   - Vector search is strictly filtered by the selected machine ID (e.g., `M-HP200` queries cover both HP-200 operational and maintenance manuals; `M-AC90` queries remain completely isolated).
   - Strict fallback mechanism: If supporting evidence is missing, the system outputs: *"The available manuals do not contain enough information."* (No general knowledge or cross-machine hallucination).

3. **Verifiable Citations:**
   - Extracts exact PDF text passages using **PyMuPDF**, retaining document ID, revision, and exact page numbers (Page 1 of the PDF matches page 1 of citations).

---

## 🛠️ Tech Stack (Strictly Python)
- **Backend:** Python 3.10+, Django, Django REST Framework (DRF)
- **Database:** SQLite / PostgreSQL / MySQL
- **PDF Extraction:** PyMuPDF (`fitz`)
- **AI / Embeddings:** Google GenAI SDK (`gemini-2.5-flash` for LLM generation, `text-embedding-004` for vector embeddings)
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap (Styled after the "Factory Dashboard" UI layout)

---

## 📁 Project Directory Structure

```text
hackathon_workspace/
├── venv/                      # Python Virtual Environment
├── hackathon_project/         # Django Project Root
│   ├── manage.py
│   ├── hackathon_project/     # Settings & URL configuration
│   ├── core/                  # Dashboard UI, Auth & RBAC Views
│   ├── ai_pipeline/           # PDF Ingestion, PyMuPDF & GenAI RAG logic
│   └── templates/             # HTML templates (Factory Dashboard theme)
└── Manuals/                   # Source PDF corpus & metadata CSV
    ├── HP200_Operations_Rev1_0.pdf
    ├── HP200_Maintenance_Rev1_0.pdf
    ├── AC90_Operations_Maintenance_Rev1_0.pdf
    └── machine_manual_index.csv