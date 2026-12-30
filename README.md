# FDE Support & Operations Co-pilot

An internal AI co-pilot for an e-commerce support team that answers policy questions via RAG with citations, checks/updates orders in SQLite, pauses for Human-in-the-Loop (HITL) approval on refunds > $50, exposes tools via FastMCP, masks PII via guardrails, traces everything in Langfuse, and runs an automated Eval Harness.

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic
- **LLM & Embeddings:** `langchain-google-genai` (Gemini)
- **Orchestration:** `langgraph` (StateGraph, MemorySaver, interrupt, Command)
- **Database:** Built-in `sqlite3` (seeded orders ORD-1001 to ORD-1003)
- **Vector Store:** In-memory cosine similarity over `data/policies.md`
- **MCP:** `mcp` (FastMCP) exposing `get_order_status` and `process_refund`
- **Observability:** `langfuse` (CallbackHandler + client) for tracing and eval scores
- **Frontend:** React (Vite) + TypeScript/JSX + Tailwind CSS
- **Deployment:** Multi-stage Dockerfile (GCP Cloud Run / Render)

## Folder Structure

```
backend/
  requirements.txt
  .env.example
  data/policies.md
  app/__init__.py
  app/db.py            # SQLite setup, seed orders, get_order, process_refund
  app/guardrails.py    # PII masking + prompt-injection blocking
  app/rag.py           # Load policies.md, chunk by section, embed, search with citations
  app/graph.py         # LangGraph StateGraph: intent_router, rag_node, db_node, response_node, HITL interrupt
  app/mcp_server.py    # FastMCP server wrapping get_order and process_refund
  app/main.py          # FastAPI: /api/chat (SSE), /api/chat/approve, /api/feedback, CORS, serve frontend/dist
  evals/dataset.json   # 8 test cases
  evals/run_evals.py   # LLM-as-a-Judge eval harness
frontend/
  index.html
  package.json
  vite.config.js       # proxies /api to http://localhost:8080
  tailwind.config.js
  postcss.config.js
  src/main.jsx
  src/App.jsx
  src/index.css
  src/lib/api.js
  src/components/Chat.jsx
  src/components/Message.jsx
  src/components/HitlCard.jsx
  src/components/FeedbackButtons.jsx
Dockerfile
README.md
```

## Prerequisites

- Python 3.11+
- Node.js 18+
- A Google Gemini API key (`GOOGLE_API_KEY`)
- Optional: Langfuse keys for tracing and evals

## Setup

### 1. Clone / create the project

All files are in this repository. No `TODO` placeholders remain.

### 2. Configure environment

```bash
cd backend
cp .env.example .env
# Edit .env and set GOOGLE_API_KEY (and optional Langfuse keys)
```

### 3. Install Python dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 4. Install frontend dependencies

```bash
cd frontend
npm install
```

---

## Terminal Commands

### (a) Run FastAPI backend

```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

Backend runs at `http://localhost:8080`. API docs at `http://localhost:8080/docs`.

### (b) Run React frontend

```bash
cd frontend
npm run dev
```

Frontend runs at `http://localhost:5173` and proxies `/api` to the FastAPI backend.

### (c) Run the Eval Harness

```bash
cd backend
python evals/run_evals.py
```

This runs 8 test cases, scores Faithfulness & Relevance with LLM-as-a-Judge, logs to Langfuse (if configured), and prints a summary table.

### (d) Build & run Docker

```bash
# Build the image
docker build -t fde-support-copilot .

# Run the container
docker run -p 8080:8080 \
  -e GOOGLE_API_KEY=your_key \
  -e LANGFUSE_PUBLIC_KEY=your_key \
  -e LANGFUSE_SECRET_KEY=your_key \
  fde-support-copilot
```

The container serves both the FastAPI backend and the built React frontend on port 8080.

## Key Features

| Feature | Implementation |
|---------|---------------|
| RAG with citations | `backend/app/rag.py` — chunks `policies.md` by section, embeds with Gemini, cosine similarity search |
| Order lookup | `backend/app/db.py` — SQLite, seeded ORD-1001 to ORD-1003 |
| Refunds <= $50 | Auto-approved via `process_refund` |
| Refunds > $50 | `langgraph.interrupt` → HITL Approve/Reject card in frontend |
| PII masking | `backend/app/guardrails.py` — regex masking for email, phone, CC, SSN |
| Prompt injection | `backend/app/guardrails.py` — blocks injection patterns |
| MCP tools | `backend/app/mcp_server.py` — `get_order_status`, `process_refund` |
| Tracing | `backend/app/main.py` — Langfuse CallbackHandler on every chat turn |
| Eval harness | `backend/evals/run_evals.py` — 8 cases, LLM-as-a-Judge, Langfuse scores |
| Streaming | SSE `/api/chat` with typing-effect token stream |
| Production serve | FastAPI serves `frontend/dist` via `StaticFiles` + SPA catch-all |

## Logs

Each step prints with a clear prefix: `[Router]`, `[RAG]`, `[DB Tool]`, `[HITL]`, `[Guardrails]`, `[Langfuse]`, `[Main]`, `[Evals]`.




BE COMMAND
cd /Users/dhavalvaghela/Documents/pythonReactFDE/backend

# Reinstall deps (picks up upgraded langgraph)
source .venv/bin/activate
pip install -r requirements.txt

# Start server
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload