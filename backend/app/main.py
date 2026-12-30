"""FastAPI application for the Enterprise FDE Support & Operations Co-pilot.

Endpoints:
  POST /api/chat           - SSE streaming chat (runs the LangGraph)
  POST /api/chat/approve   - Human-in-the-Loop approve/reject for refunds > $50
  POST /api/feedback       - Thumbs up/down feedback logged to Langfuse
  GET  /health             - Health check

In production, serves the built React app from frontend/dist.
"""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
from langfuse import observe

from app.graph import graph
from app.db import init_db
from app import guardrails
from langgraph.types import Command

# ---------------------------------------------------------------------------
# Load environment
# ---------------------------------------------------------------------------

load_dotenv()

# ---------------------------------------------------------------------------
# Langfuse observability
# ---------------------------------------------------------------------------

langfuse_client = None
langfuse_handler = None

LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY")
LANGFUSE_HOST = os.getenv("LANGFUSE_HOST")

if LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY:
    try:
        from langfuse import Langfuse
        from langfuse.langchain import CallbackHandler

        langfuse_client = Langfuse(
            public_key=LANGFUSE_PUBLIC_KEY,
            secret_key=LANGFUSE_SECRET_KEY,
            host=LANGFUSE_HOST,
        )
        langfuse_handler = CallbackHandler()
        print("[Langfuse] Observability enabled")
    except Exception as exc:  # noqa: BLE001
        print(f"[Langfuse] Disabled (init failed): {exc}")
else:
    print("[Langfuse] Disabled (no LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY)")


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    thread_id: Optional[str] = "default"


class ApproveRequest(BaseModel):
    thread_id: str
    approved: bool


class FeedbackRequest(BaseModel):
    thread_id: str
    score: int  # 1 for up, 0 for down
    comment: Optional[str] = None


# ---------------------------------------------------------------------------
# App lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    rag_mod = __import__("app.rag", fromlist=["load_policies"])
    rag_mod.load_policies()
    print("[Main] Startup complete")
    yield
    if langfuse_client:
        langfuse_client.shutdown()
    print("[Main] Shutdown complete")


app = FastAPI(title="FDE Support & Operations Co-pilot", lifespan=lifespan)

# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_URL", "http://localhost:5173"), "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _format_sse(event: str, data: dict) -> str:
    """Format a Server-Sent Event."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@observe(name="support-chat", as_type="chain")
def _run_graph_with_interrupt(message: str, thread_id: str):
    """Run the graph, returning either a final response or an interrupt payload.

    Returns (response_text, citations, hitl_payload_or_None).

    In langgraph 1.x, hitting interrupt() causes graph.invoke() to return
    {'__interrupt__': [Interrupt(value={...})]} instead of a final state.
    """
    config = {"configurable": {"thread_id": thread_id}}
    # Pass Langfuse callback handler for tracing if configured
    if langfuse_handler is not None:
        config["callbacks"] = [langfuse_handler]
    input_state = {"user_input": message}

    # Guardrails: mask PII and block injection
    safe_input, is_safe = guardrails.guard_input(message)
    print (f"[Main] Guardrails result: is_safe={is_safe} safe_input={safe_input[:80]}...")  
    input_state["user_input"] = safe_input
    if not is_safe:
        return (
            "I can't process that request because it appears to contain a prompt-injection attempt. "
            "Please rephrase your question.",
            [],
            None,
        )

    try:
        result = graph.invoke(input_state, config=config)
    except Exception as exc:  # noqa: BLE001
        print(f"[Main] Graph error: {exc}")
        return (
            "I'm sorry, something went wrong processing your request. Please try again.",
            [],
            None,
        )

    # LangGraph versions can expose interrupts either in invoke() result or in
    # the checkpointer snapshot/tasks. Read both so HITL works across upgrades.
    snapshot = graph.get_state(config)
    interrupts = result.get("__interrupt__") if isinstance(result, dict) else None
    if not interrupts:
        for task in snapshot.tasks:
            if task.interrupts:
                interrupts = task.interrupts
                break

    if interrupts:
        interrupt_value = interrupts[0].value if interrupts else None
        state_values = snapshot.values if snapshot.values else {}
        interrupt_message = ""
        if isinstance(interrupt_value, dict):
            interrupt_message = interrupt_value.get("message", "")
        return (
            state_values.get("response") or interrupt_message,
            state_values.get("citations", []),
            interrupt_value,
        )

    # Normal completion: read final state from the checkpointer
    state_values = snapshot.values if snapshot.values else {}
    response_text = state_values.get("response", "")
    if isinstance(response_text, list):
        response_text = "".join(str(part) for part in response_text)
    elif not isinstance(response_text, str):
        response_text = str(response_text)
    if not response_text:
        response_text = "I couldn't generate a response for this request. Please try again."
    return (response_text, state_values.get("citations", []), None)


def _resume_graph_after_hitl(thread_id: str, approved: bool):
    """Resume the graph after a HITL approve/reject decision."""
    config = {"configurable": {"thread_id": thread_id}}
    try:
        graph.invoke(Command(resume=approved), config=config)
    except Exception as exc:  # noqa: BLE001
        print(f"[Main] HITL resume error: {exc}")
        raise

    snapshot = graph.get_state(config)
    state_values = snapshot.values if snapshot.values else {}

    response = state_values.get("response", "")
    # Fallback: if graph didn't persist a response after resume, set it based on decision
    if not response:
        if approved:
            response = "Refund processed successfully."
        else:
            response = f"Refund for order was rejected."

    return (
        response,
        state_values.get("citations", []),
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/api/chat")
async def chat(request: ChatRequest, http_request: Request):
    """Stream the assistant's response via Server-Sent Events.

    If a refund > $50 requires HITL approval, streams a hitl_required event
    and waits for /api/chat/approve before continuing.
    """
    message = request.message.strip()
    thread_id = request.thread_id or "default"
    print(f"[Main] /api/chat thread={thread_id} message={message[:80]}...")

    async def event_stream():
        # Run the potentially blocking graph call in a thread
        loop = asyncio.get_event_loop()
        response_text, citations, hitl_payload = await loop.run_in_executor(
            None, _run_graph_with_interrupt, message, thread_id
        )
        print(
            f"[Main] /api/chat result thread={thread_id} "
            f"response_chars={len(response_text)} citations={len(citations)} "
            f"hitl={hitl_payload is not None}"
        )

        if hitl_payload is not None:
            hitl_message = hitl_payload.get("message") or "This refund requires human approval."
            hitl_response = response_text or hitl_message
            if isinstance(hitl_response, list):
                hitl_response = "".join(str(part) for part in hitl_response)
            elif not isinstance(hitl_response, str):
                hitl_response = str(hitl_response)
            if langfuse_client:
                langfuse_client.flush()
            yield _format_sse("hitl_required", {
                "thread_id": thread_id,
                "order_id": hitl_payload.get("order_id"),
                "amount": hitl_payload.get("amount"),
                "message": hitl_message,
                "response": hitl_response,
            })
            return

        # Stream the response text in chunks for a typing effect
        if isinstance(response_text, list):
            response_text = "".join(str(part) for part in response_text)
        elif not isinstance(response_text, str):
            response_text = str(response_text)
        words = response_text.split()
        chunk_size = 5
        for i in range(0, len(words), chunk_size):
            chunk = " ".join(words[i:i + chunk_size])
            if i + chunk_size < len(words):
                chunk += " "
            yield _format_sse("token", {"text": chunk})
            await asyncio.sleep(0.02)

        # Final event with citations and metadata
        final_response = response_text or "I couldn't generate a response for this request. Please try again."
        yield _format_sse("complete", {
            "thread_id": thread_id,
            "citations": citations,
            "response": final_response,
        })
        if langfuse_client:
            langfuse_client.flush()

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/api/chat/approve")
async def chat_approve(request: ApproveRequest):
    """Approve or reject a HITL refund request and resume the graph."""
    thread_id = request.thread_id
    approved = request.approved
    print(f"[Main] /api/chat/approve thread={thread_id} approved={approved}")

    try:
        response_text, citations = _resume_graph_after_hitl(thread_id, approved)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc))

    # Log feedback to Langfuse if available
    if langfuse_client:
        try:
            langfuse_client.create_score(
                trace_id=thread_id,
                name="hitl_approval",
                value=1 if approved else 0,
            )
            langfuse_client.flush()
        except Exception as exc:  # noqa: BLE001
            print(f"[Langfuse] HITL score error: {exc}")

    if langfuse_client:
        langfuse_client.flush()

    return {
        "success": True,
        "approved": approved,
        "response": response_text,
        "citations": citations,
    }


@app.post("/api/feedback")
async def feedback(request: FeedbackRequest):
    """Log thumbs up/down feedback to Langfuse."""
    if not langfuse_client:
        return {"success": False, "message": "Langfuse not configured"}

    try:
        langfuse_client.create_score(
            trace_id=request.thread_id,
            name="user_feedback",
            value=request.score,
            comment=request.comment,
        )
        langfuse_client.flush()
        print(f"[Langfuse] Feedback logged: thread={request.thread_id} score={request.score}")
        return {"success": True}
    except Exception as exc:  # noqa: BLE001
        print(f"[Langfuse] Feedback error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


# ---------------------------------------------------------------------------
# Serve frontend (production)
# ---------------------------------------------------------------------------

FRONTEND_DIST = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "dist")


@app.get("/")
async def serve_index():
    index_path = os.path.join(FRONTEND_DIST, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "FDE Support & Operations Co-pilot API. Build the frontend first."}


# Mount static files (JS, CSS, assets) under /assets
if os.path.isdir(FRONTEND_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="assets")
    # Catch-all: serve index.html for client-side routing
    @app.get("/{full_path:path}")
    async def spa_catch_all(full_path: str):
        file_path = os.path.join(FRONTEND_DIST, full_path)
        if os.path.exists(file_path) and not os.path.isdir(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))
