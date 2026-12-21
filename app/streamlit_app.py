"""PaperPilot: Premium Agentic RAG Research Assistant UI."""
from __future__ import annotations

import html
import json
import os
import sys
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv

# Ensure `app/` and project root imports resolve regardless of working directory
APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
for _p in (str(APP_DIR), str(PROJECT_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _sync_streamlit_secrets() -> None:
    """Populate os.environ from st.secrets when running on Streamlit Community Cloud."""
    try:
        for key in ("GOOGLE_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "LLM_PROVIDER", "API_URL"):
            val = st.secrets.get(key)
            if val and not os.getenv(key):
                os.environ[key] = str(val)
    except Exception:
        pass


_sync_streamlit_secrets()

from components import (  # noqa: E402
    LOGO_PATH,
    USER_AVATAR_PATH,
    attach_pdfs_dialog,
    get_display_title,
    render_agent_activity_history,
    render_empty_state,
    render_header,
    render_message_actions,
    render_sidebar,
    render_sources,
)
from styles import build_css  # noqa: E402

load_dotenv()
API_URL = os.getenv("API_URL", "http://127.0.0.1:8002")

# ---------------- PAGE CONFIG ----------------
st.set_page_config(
    page_title="PaperPilot — Agentic Research Assistant",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else "📚",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------- SESSION STATE DEFAULTS ----------------
if "theme" not in st.session_state:
    st.session_state.theme = "dark"
if "custom_titles" not in st.session_state:
    st.session_state.custom_titles = {}
if "message_feedback" not in st.session_state:
    st.session_state.message_feedback = {}
if "activity_logs" not in st.session_state:
    st.session_state.activity_logs = {}
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
if "research_mode" not in st.session_state:
    st.session_state.research_mode = "Standard Q&A"
if "composer_input" not in st.session_state:
    st.session_state.composer_input = ""

st.markdown(build_css(st.session_state.theme), unsafe_allow_html=True)


# ---------------- BACKEND MODE (EXTERNAL FASTAPI OR EMBEDDED STREAMLIT CLOUD) ----------------
EMBEDDED_ENGINE = False


@st.cache_resource(show_spinner=False)
def _init_embedded_engine() -> bool:
    """Initialize SQLite storage and verify/build Chroma index on a fresh deploy."""
    from researchpilot import config, ingestion, retrieval, storage

    storage.init_db()
    config.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    if not retrieval.index_is_ready() and config.DATA_DIR.exists():
        if list(config.DATA_DIR.glob("*.pdf")):
            ingestion.build_index()
    return retrieval.index_is_ready()


def _embedded_get(path: str) -> dict:
    from researchpilot import llm as rp_llm
    from researchpilot import retrieval, storage

    if path == "/health":
        docs = storage.list_documents()
        return {
            "status": "PaperPilot embedded engine running",
            "index_ready": retrieval.index_is_ready(),
            "document_count": len(docs),
        }
    if path == "/documents":
        return {"documents": storage.list_documents()}
    if path == "/conversations":
        return {"conversations": storage.list_conversations()}
    if path == "/models":
        return {"default": rp_llm.LLM_PROVIDER, "providers": rp_llm.get_available_providers()}
    if path.startswith("/conversations/"):
        cid = path.split("/conversations/", 1)[1]
        conv = storage.get_conversation(cid)
        if not conv:
            raise ValueError(f"Conversation '{cid}' not found.")
        return conv
    raise ValueError(f"Unsupported GET path: {path}")


def _embedded_post(path: str, json_body: dict | None = None) -> dict:
    from researchpilot import storage

    if path == "/conversations":
        title = (json_body or {}).get("title", "New conversation")
        return storage.create_conversation(title=title)
    raise ValueError(f"Unsupported POST path: {path}")


def _embedded_delete(path: str) -> dict:
    from researchpilot import ingestion, storage

    if path == "/documents":
        return {"deleted": ingestion.delete_all_documents()}
    if path.startswith("/documents/"):
        doc_id = path.split("/documents/", 1)[1]
        return {"deleted": ingestion.delete_document(doc_id)}
    if path.startswith("/conversations/"):
        cid = path.split("/conversations/", 1)[1]
        return {"deleted": storage.delete_conversation(cid)}
    raise ValueError(f"Unsupported DELETE path: {path}")


def _embedded_upload(files: list[tuple[str, bytes]]) -> list[dict]:
    from researchpilot import ingestion

    return ingestion.ingest_uploaded_pdfs(files)


def _embedded_stream_events(question: str, mode: str, llm_provider: str, cid: str):
    from researchpilot import api as rp_api
    from researchpilot import storage
    from researchpilot.graph import initial_state, research_graph

    chat_history = storage.get_recent_messages(cid, limit=8)
    storage.add_message(cid, "user", question, llm_provider=llm_provider)

    state = initial_state(
        question,
        mode=mode,
        llm_provider=llm_provider,
        chat_history=chat_history,
    )
    final_state: dict = {}
    for step in research_graph.stream(state, stream_mode="updates"):
        for node_name, node_update in step.items():
            if node_update:
                final_state.update(node_update)
            if node_name == "router":
                route = (node_update or {}).get("route", "simple_qa")
                yield {
                    "type": "status",
                    "node": "router",
                    "route": route,
                    "message": rp_api.ROUTE_MESSAGES.get(route, f"Route: {route}"),
                }
            elif node_name in rp_api.NODE_MESSAGES:
                yield {
                    "type": "status",
                    "node": node_name,
                    "message": rp_api.NODE_MESSAGES[node_name],
                    "detail": rp_api._node_detail(node_name, node_update),
                }

    answer = final_state.get("answer", "")
    sources = rp_api._format_sources(final_state.get("retrieved_evidence", []))
    web_sources = rp_api._format_web_sources(final_state.get("web_evidence", []))
    citation_audit = final_state.get("citation_audit", {})
    route_used = final_state.get("route")

    storage.add_message(
        cid,
        "assistant",
        answer,
        sources=sources,
        web_sources=web_sources,
        citation_audit=citation_audit,
        route=route_used,
        llm_provider=llm_provider,
    )
    yield {
        "type": "complete",
        "answer": answer,
        "sources": sources,
        "web_sources": web_sources,
        "citation_audit": citation_audit,
        "route": route_used,
        "llm_provider": llm_provider,
        "conversation_id": cid,
    }


def api_get(path: str, timeout: int = 10) -> dict:
    if EMBEDDED_ENGINE:
        return _embedded_get(path)
    resp = requests.get(f"{API_URL}{path}", timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def api_post(path: str, json_body: dict | None = None, timeout: int = 15) -> dict:
    if EMBEDDED_ENGINE:
        return _embedded_post(path, json_body)
    resp = requests.post(f"{API_URL}{path}", json=json_body, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def api_delete(path: str, timeout: int = 15) -> dict:
    if EMBEDDED_ENGINE:
        return _embedded_delete(path)
    resp = requests.delete(f"{API_URL}{path}", timeout=timeout)
    resp.raise_for_status()
    return resp.json()


# ---------------- FETCH BACKEND STATE ----------------
engine_online = False
index_ready = False
documents: list[dict] = []
conversations: list[dict] = []
providers: list[dict] = [
    {"id": "groq", "label": "Groq", "model": "openai/gpt-oss-120b", "configured": True, "default": True},
    {"id": "google_genai", "label": "Google Gemini", "model": "gemini-3.5-flash-lite", "configured": True, "default": False},
    {"id": "openai", "label": "OpenAI", "model": "gpt-4o-mini", "configured": True, "default": False},
]

try:
    health = requests.get(f"{API_URL}/health", timeout=2).json()
    engine_online = True
    index_ready = health.get("index_ready", False)
    documents = api_get("/documents", timeout=5).get("documents", [])
    conversations = api_get("/conversations", timeout=5).get("conversations", [])
    providers = api_get("/models", timeout=5).get("providers", providers)
except requests.exceptions.RequestException:
    EMBEDDED_ENGINE = True
    try:
        index_ready = _init_embedded_engine()
        engine_online = True
        documents = api_get("/documents").get("documents", [])
        conversations = api_get("/conversations").get("conversations", [])
        providers = api_get("/models").get("providers", providers)
    except Exception:
        engine_online = False

if "active_conversation_id" not in st.session_state:
    st.session_state.active_conversation_id = (
        conversations[0]["conversation_id"] if conversations else None
    )

if "llm_provider" not in st.session_state:
    default_p = next((p["id"] for p in providers if p.get("default")), "groq")
    st.session_state.llm_provider = default_p

provider_ids = [p["id"] for p in providers]
provider_map = {p["id"]: p for p in providers}
if st.session_state.llm_provider not in provider_ids and provider_ids:
    st.session_state.llm_provider = provider_ids[0]


def create_new_chat() -> None:
    if not engine_online:
        st.error("Research engine is offline.")
        return
    try:
        created = api_post("/conversations", {"title": "New conversation"})
        st.session_state.active_conversation_id = created["conversation_id"]
        st.rerun()
    except Exception as exc:
        st.error(f"Could not create chat: {exc}")


# ---------------- SIDEBAR ----------------
render_sidebar(
    engine_online=engine_online,
    conversations=conversations,
    documents=documents,
    api_post_fn=api_post,
    api_delete_fn=api_delete,
)


# ---------------- ACTIVE CONVERSATION LOAD ----------------
active_cid = st.session_state.active_conversation_id
active_messages: list[dict] = []
active_conv_obj = next((c for c in conversations if c["conversation_id"] == active_cid), None)

if engine_online and active_cid:
    try:
        conv_data = api_get(f"/conversations/{active_cid}", timeout=5)
        active_messages = conv_data.get("messages", [])
        if not active_conv_obj:
            active_conv_obj = conv_data
    except requests.exceptions.HTTPError:
        st.session_state.active_conversation_id = None
        active_cid = None
    except requests.exceptions.RequestException:
        pass

active_title = get_display_title(active_conv_obj) if active_conv_obj else "New conversation"


# ---------------- MAIN CHAT HEADER ----------------
render_header(
    title=active_title,
    mode_label=st.session_state.research_mode,
)

if not engine_online:
    st.warning("Research engine is offline. Start the FastAPI server on port 8002 to send queries or upload papers.")


# ---------------- CONVERSATION AREA ----------------
def trigger_prompt(prompt_text: str) -> None:
    st.session_state.pending_prompt = prompt_text
    st.rerun()


chat_area = st.container(key="pp_chat_area")

with chat_area:
    if not active_messages and not st.session_state.pending_prompt:
        clicked_suggestion = render_empty_state(documents)
        if clicked_suggestion:
            trigger_prompt(clicked_suggestion)
    else:
        assistant_avatar = str(LOGO_PATH) if LOGO_PATH.exists() else None
        user_avatar = str(USER_AVATAR_PATH) if USER_AVATAR_PATH.exists() else None
        conv_activity_map = st.session_state.activity_logs.get(active_cid or "", {})

        for idx, message in enumerate(active_messages):
            role = message.get("role", "assistant")
            content = message.get("content", "")

            if role == "user":
                with st.chat_message("user", avatar=user_avatar):
                    st.markdown(
                        f'<div class="pp-user-bubble">{html.escape(content)}</div>',
                        unsafe_allow_html=True,
                    )
            else:
                with st.chat_message("assistant", avatar=assistant_avatar):
                    msg_key = message.get("message_id") or f"pos_{idx}"
                    recorded_events = conv_activity_map.get(msg_key)
                    if recorded_events:
                        render_agent_activity_history(recorded_events)

                    st.markdown(content)

                    render_sources(
                        message.get("sources"),
                        message.get("web_sources"),
                        message.get("citation_audit"),
                    )

                    meta_parts = [p for p in (message.get("route"), message.get("llm_provider")) if p]
                    if meta_parts:
                        st.markdown(
                            f'<div class="pp-msg-footer">{" · ".join(html.escape(p) for p in meta_parts)}</div>',
                            unsafe_allow_html=True,
                        )

                    render_message_actions(
                        message=message,
                        msg_index=idx,
                    )


# ---------------- UNIFIED STICKY BOTTOM COMPOSER ----------------
def _submit_composer() -> None:
    text = (st.session_state.get("composer_input") or "").strip()
    if text:
        st.session_state.pending_prompt = text
        st.session_state.composer_input = ""


with st.container(key="pp_unified_composer"):
    st.text_area(
        "Message",
        placeholder="Ask PaperPilot about your research papers...",
        height=56,
        label_visibility="collapsed",
        key="composer_input",
    )

    # Attached / indexed PDF chips inside the top section
    if documents:
        chips_html = "".join(
            f'<span class="pp-chip" title="{html.escape(d["file_name"])}">'
            f'{html.escape(d["file_name"][:24] + ("..." if len(d["file_name"]) > 24 else ""))}'
            f' · {d["page_count"]}p</span>'
            for d in documents[:5]
        )
        if len(documents) > 5:
            chips_html += f'<span class="pp-chip">+{len(documents) - 5} more</span>'
        st.markdown(f'<div class="pp-doc-chips">{chips_html}</div>', unsafe_allow_html=True)

    st.markdown('<div class="pp-composer-divider"></div>', unsafe_allow_html=True)

    with st.container(key="pp_composer_toolbar", horizontal=True, vertical_alignment="center", gap="small"):
        if st.button("Attach", icon=":material/attach_file:", key="open_attach_dialog", width="content", help="Attach PDF research papers"):
            attach_pdfs_dialog(
                API_URL,
                engine_online,
                upload_fn=_embedded_upload if EMBEDDED_ENGINE else None,
            )

        st.markdown('<div style="flex:1;"></div>', unsafe_allow_html=True)

        with st.popover("Select model", width="content"):
            st.radio(
                "Model",
                options=provider_ids,
                format_func=lambda pid: (
                    f"{provider_map[pid]['label']} · {provider_map[pid]['model']}"
                    + ("" if provider_map[pid].get("configured", True) else " (key missing)")
                ),
                label_visibility="collapsed",
                key="llm_provider",
            )

        with st.popover(st.session_state.research_mode, width="content"):
            st.radio(
                "Research mode",
                options=["Standard Q&A", "Deep Research", "Paper Comparison"],
                label_visibility="collapsed",
                key="research_mode",
            )

        with st.container(key="pp_composer_send", width="content"):
            st.button(
                "↑",
                key="composer_send_btn",
                on_click=_submit_composer,
                help="Send message",
            )

selected_provider = st.session_state.llm_provider
question = st.session_state.pending_prompt
if st.session_state.pending_prompt:
    st.session_state.pending_prompt = None


# ---------------- PROCESS QUESTION (RENDERED ABOVE COMPOSER) ----------------
if question:
    if not engine_online:
        with chat_area:
            st.error("Research engine is offline. Start the FastAPI server first.")
        st.stop()

    if not st.session_state.active_conversation_id:
        created = api_post("/conversations", {"title": "New conversation"})
        st.session_state.active_conversation_id = created["conversation_id"]

    cid = st.session_state.active_conversation_id
    selected_mode = st.session_state.research_mode

    assistant_avatar = str(LOGO_PATH) if LOGO_PATH.exists() else None
    user_avatar = str(USER_AVATAR_PATH) if USER_AVATAR_PATH.exists() else None

    with chat_area:
        with st.chat_message("user", avatar=user_avatar):
            st.markdown(
                f'<div class="pp-user-bubble">{html.escape(question)}</div>',
                unsafe_allow_html=True,
            )

        with st.chat_message("assistant", avatar=assistant_avatar):
            # Clicking any Streamlit button interrupts the current script run and aborts streaming
            st.button("Stop generating", key="stop_stream_btn", width="content")

            try:
                answer, sources, web_sources, citation_audit, route_used = None, [], [], {}, None
                recorded_steps: list[dict] = []

                with st.status("Understanding the question...", expanded=True) as status:
                    if EMBEDDED_ENGINE:
                        event_iter = _embedded_stream_events(
                            question=question,
                            mode=selected_mode,
                            llm_provider=selected_provider,
                            cid=cid,
                        )
                    else:
                        response = requests.post(
                            f"{API_URL}/ask-stream",
                            json={
                                "question": question,
                                "mode": selected_mode,
                                "llm_provider": selected_provider,
                                "conversation_id": cid,
                            },
                            stream=True,
                            timeout=300,
                        )
                        response.raise_for_status()
                        event_iter = (
                            json.loads(line)
                            for line in response.iter_lines(decode_unicode=True)
                            if line
                        )

                    for event in event_iter:

                        if event["type"] == "status":
                            recorded_steps.append(event)
                            if event.get("node") == "router" and event.get("route"):
                                route_used = event["route"]
                                st.write(f"**Route:** `{route_used}` — {event['message']}")
                            else:
                                detail = f" *({event['detail']})*" if event.get("detail") else ""
                                st.write(f"{event['message']}{detail}")
                                status.update(label=event["message"])
                        elif event["type"] == "error":
                            raise RuntimeError(event["message"])
                        elif event["type"] == "complete":
                            answer = event.get("answer")
                            sources = event.get("sources", [])
                            web_sources = event.get("web_sources", [])
                            citation_audit = event.get("citation_audit", {})
                            route_used = event.get("route") or route_used

                    if answer is None:
                        raise RuntimeError("No final response received from the API.")

                    status.update(label="Research completed", state="complete", expanded=False)

                # Persist activity steps in session state for the newly added assistant message
                try:
                    updated_conv = api_get(f"/conversations/{cid}", timeout=5)
                    msgs = updated_conv.get("messages", [])
                    if msgs and msgs[-1].get("role") == "assistant":
                        mid = msgs[-1].get("message_id")
                        if mid:
                            st.session_state.activity_logs.setdefault(cid, {})[mid] = recorded_steps
                except Exception:
                    pass

                st.markdown(answer)
                render_sources(sources, web_sources, citation_audit)
                st.rerun()

            except Exception as e:
                st.error(f"Research request failed: {e}")
