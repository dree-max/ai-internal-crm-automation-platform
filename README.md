# AI Internal CRM & Automation Platform

A practical, modular internal CRM and workflow automation MVP combining a Kanban sales pipeline, AI document processing, human-in-the-loop proposal generation, automated follow-up sequences, and an event-driven workflow engine.

## Architecture

```mermaid
flowchart LR
    UI["Next.js Kanban & CRM UI"] --> API["FastAPI Backend"]
    API --> DB[("PostgreSQL / SQLite")]
    API --> BUS["Workflow Event Bus"]
    BUS --> DOC["AI Document Extraction"]
    BUS --> FU["Follow-Up Sequence Engine"]
    BUS --> ONB["Onboarding / Invoicing Stubs"]
    DOC --> AI["OpenAI / Claude / Local Fallback"]
```

### Why This Structure?
- **Core CRM vs. Workflows:** Core CRM entities (`Lead`, `Activity`, `Document`, `Proposal`, `FollowUp`) emit domain events (`document.uploaded`, `opportunity.stage_changed`, `follow_up.reply_received`).
- **Extensible by Design:** New workflows (e.g., Invoice Generation, Client Onboarding) subscribe to domain events in `backend/app/workflows/handlers.py` and log every execution to `workflow_runs` without modifying core CRM models or routes.
- **Zero-Key Local Demo:** Works out of the box with SQLite and a deterministic local extractor/drafter, and switches cleanly to PostgreSQL + OpenAI/Claude via `.env`.

## Quick Start

### 1. Backend (FastAPI)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Run tests:

```powershell
cd backend
.\.venv\Scripts\pytest -v
```

### 2. Frontend (Next.js)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open [http://localhost:3000](http://localhost:3000).
