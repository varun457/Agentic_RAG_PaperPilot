"""FastAPI backend that streams LangGraph progress as NDJSON to the Streamlit UI."""
import json
import logging

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .graph import initial_state, research_graph
from .retrieval import index_is_ready

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="PaperPilot AI engine")

NODE_MESSAGES = {
    "planner": "Planning research questions...",
    "retrieval": "Retrieving relevant research passages...",
    "grader": "Evaluating retrieved evidence...",
    "rewriter": "Improving search queries...",
    "web_search": "Searching external sources...",
    "answer": "Generating your response...",
    "comparison": "Generating your response...",
    "general_qa": "Generating your response...",
    "citation_check": "Verifying citations...",
}
ROUTE_MESSAGES = {
    "general_qa": "General Q&A identified",
    "simple_qa": "Document Q&A identified",
    "deep_research": "Deep Research identified",
}


class StreamQueryRequest(BaseModel):
    question: str
    mode: str = "Standard Q&A"


def _event(**payload) -> str:
    return json.dumps(payload) + "\n"


def research_stream(request: StreamQueryRequest):
    yield _event(type="status", message="Understanding your question...")
    final_state: dict = {}

    try:
        for update in research_graph.stream(
            initial_state(request.question, request.mode), stream_mode="updates"
        ):
            for node_name, node_update in update.items():
                final_state.update(node_update or {})
                route = final_state.get("route")

                if node_name == "router":
                    message = ROUTE_MESSAGES.get(route, "Research route identified")
                else:
                    message = NODE_MESSAGES.get(node_name, f"Processing: {node_name}")

                yield _event(type="status", message=message, route=route)
    except Exception as exc:
        logging.exception("Research pipeline failed")
        yield _event(type="error", message=f"{type(exc).__name__}: {exc}")
        return

    yield _event(
        type="complete",
        answer=final_state.get("answer", "No answer generated."),
        sources=final_state.get("retrieved_evidence", []),
        web_sources=final_state.get("web_evidence", []),
        citation_audit=final_state.get("citation_audit", {}),
    )


@app.post("/ask-stream")
def ask_stream(request: StreamQueryRequest):
    return StreamingResponse(research_stream(request), media_type="application/x-ndjson")


@app.get("/health")
def health():
    return {"status": "PaperPilot streaming engine running", "index_ready": index_is_ready()}
