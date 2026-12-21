"""FastAPI backend that streams LangGraph progress as NDJSON to the Streamlit UI."""
import json
import logging

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from . import ingestion, llm, storage
from .config import LLM_PROVIDER, MODEL_CONFIG
from .graph import initial_state, research_graph
from .retrieval import index_is_ready

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="PaperPilot AI engine")
storage.init_db()

NODE_MESSAGES = {
    "simple_qa": "Preparing search query...",
    "planner": "Planning research sub-questions...",
    "retrieval": "Retrieving relevant document passages...",
    "grader": "Evaluating retrieved evidence...",
    "rewriter": "Rewriting search queries...",
    "web_search": "Searching the web for external sources...",
    "answer": "Generating answer...",
    "comparison": "Generating structured paper comparison...",
    "general_qa": "Generating response...",
    "citation_check": "Verifying citations...",
}
ROUTE_MESSAGES = {
    "general_qa": "General Q&A route identified",
    "web_qa": "Web search route identified",
    "simple_qa": "Document Q&A route identified",
    "deep_research": "Deep Research route identified",
}


class StreamQueryRequest(BaseModel):
    question: str
    mode: str = "Standard Q&A"
    llm_provider: str = LLM_PROVIDER
    conversation_id: str | None = None


class CreateConversationRequest(BaseModel):
    title: str = "New conversation"


def _event(**payload) -> str:
    return json.dumps(payload) + "\n"


def _node_detail(node_name: str, node_update: dict) -> str | None:
    if not node_update:
        return None
    if node_name == "planner" and node_update.get("sub_questions"):
        return f"{len(node_update['sub_questions'])} sub-questions planned"
    if node_name == "retrieval" and "retrieved_evidence" in node_update:
        return f"{len(node_update['retrieved_evidence'])} passages retrieved"
    if node_name == "grader" and "evidence_grade" in node_update:
        return f"Evidence grade: {node_update['evidence_grade']}"
    if node_name == "rewriter" and "retry_count" in node_update:
        return f"Retry {node_update['retry_count']}"
    if node_name == "web_search" and "web_evidence" in node_update:
        return f"{len(node_update['web_evidence'])} web results found"
    if node_name == "citation_check" and "citation_audit" in node_update:
        audit = node_update["citation_audit"]
        return f"Verified {audit.get('verified_citations', 0)}/{audit.get('total_citations', 0)} citations"
    return None


def research_stream(request: StreamQueryRequest):
    if request.llm_provider not in MODEL_CONFIG:
        yield _event(
            type="error",
            message=f"Unsupported LLM provider '{request.llm_provider}'. Choose from {list(MODEL_CONFIG)}.",
        )
        return

    chat_history: list[dict[str, str]] = []
    if request.conversation_id:
        chat_history = storage.get_recent_messages(request.conversation_id, limit=8)
        storage.add_message(
            conversation_id=request.conversation_id,
            role="user",
            content=request.question,
            llm_provider=request.llm_provider,
        )

    yield _event(type="status", message="Understanding the question...")
    final_state: dict = {}

    try:
        state_in = initial_state(
            request.question,
            request.mode,
            llm_provider=request.llm_provider,
            chat_history=chat_history,
        )
        for update in research_graph.stream(state_in, stream_mode="updates"):
            for node_name, node_update in update.items():
                final_state.update(node_update or {})
                if node_name == "analysis_router":
                    continue
                route = final_state.get("route")

                if node_name == "router":
                    message = ROUTE_MESSAGES.get(route, "Research route identified")
                    detail = None
                else:
                    message = NODE_MESSAGES.get(node_name, f"Processing: {node_name}")
                    detail = _node_detail(node_name, node_update or {})

                payload: dict = {"type": "status", "node": node_name, "message": message}
                if route:
                    payload["route"] = route
                if detail:
                    payload["detail"] = detail
                yield _event(**payload)
    except Exception as exc:
        logging.exception("Research pipeline failed")
        yield _event(type="error", message=f"{type(exc).__name__}: {exc}")
        return

    answer = final_state.get("answer", "No answer generated.")
    sources = final_state.get("retrieved_evidence", [])
    web_sources = final_state.get("web_evidence", [])
    citation_audit = final_state.get("citation_audit", {})
    route = final_state.get("route")

    if request.conversation_id:
        storage.add_message(
            conversation_id=request.conversation_id,
            role="assistant",
            content=answer,
            sources=sources,
            web_sources=web_sources,
            citation_audit=citation_audit,
            route=route,
            llm_provider=request.llm_provider,
        )

    yield _event(
        type="complete",
        answer=answer,
        sources=sources,
        web_sources=web_sources,
        citation_audit=citation_audit,
        route=route,
        llm_provider=request.llm_provider,
        conversation_id=request.conversation_id,
    )


@app.post("/ask-stream")
def ask_stream(request: StreamQueryRequest):
    return StreamingResponse(research_stream(request), media_type="application/x-ndjson")


@app.get("/health")
def health():
    return {
        "status": "PaperPilot streaming engine running",
        "index_ready": index_is_ready(),
        "document_count": len(storage.list_documents()),
    }


@app.get("/models")
def list_models():
    return {"providers": llm.get_available_providers(), "default": LLM_PROVIDER}


@app.get("/conversations")
def list_conversations():
    return {"conversations": storage.list_conversations()}


@app.post("/conversations")
def create_conversation(request: CreateConversationRequest | None = None):
    title = request.title if request else "New conversation"
    return storage.create_conversation(title=title)


@app.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str):
    conv = storage.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conv


@app.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str):
    if not storage.delete_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"status": "deleted", "conversation_id": conversation_id}


@app.get("/documents")
def list_documents():
    return {"documents": storage.list_documents(), "index_ready": index_is_ready()}


@app.post("/documents/upload")
async def upload_documents(files: list[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    results = []
    for upload in files:
        filename = upload.filename or "document.pdf"
        try:
            content = await upload.read()
            outcome = ingestion.ingest_pdf_bytes(filename, content)
            results.append({"file_name": filename, **outcome})
        except ValueError as exc:
            results.append({"file_name": filename, "status": "error", "message": str(exc)})
        except Exception as exc:
            logging.exception("Failed to ingest %s", filename)
            results.append({
                "file_name": filename,
                "status": "error",
                "message": f"Indexing failed: {type(exc).__name__}: {exc}",
            })

    return {"results": results, "documents": storage.list_documents(), "index_ready": index_is_ready()}


@app.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    if not ingestion.delete_document(doc_id):
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
    return {"status": "deleted", "doc_id": doc_id, "index_ready": index_is_ready()}


@app.delete("/documents")
def delete_all_documents():
    deleted_count = ingestion.delete_all_documents()
    return {"status": "cleared", "deleted_count": deleted_count, "index_ready": index_is_ready()}
