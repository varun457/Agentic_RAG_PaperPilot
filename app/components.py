"""Modular UI components for PaperPilot."""
from __future__ import annotations

import base64
import html
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

import requests
import streamlit as st
import streamlit.components.v1 as components

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "static" / "assets"
LOGO_PATH = ASSETS_DIR / "paperpilot_logo.jpg"
USER_AVATAR_PATH = ASSETS_DIR / "user_avatar.jpg"


@st.cache_data(show_spinner=False)
def _asset_data_uri(path_str: str) -> str:
    """Return a base64 data URI for a local asset path."""
    p = Path(path_str)
    if not p.exists():
        return ""
    ext = p.suffix.lstrip(".").lower() or "jpeg"
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
    encoded = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def get_logo_uri() -> str:
    return _asset_data_uri(str(LOGO_PATH))


def get_user_avatar_uri() -> str:
    return _asset_data_uri(str(USER_AVATAR_PATH))


def format_timestamp(iso_str: str) -> str:
    """Format an ISO timestamp into a concise local date/time string."""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.astimezone().strftime("%d %b, %H:%M")
    except Exception:
        return (iso_str or "")[:16]


def group_conversations_by_date(conversations: list[dict]) -> dict[str, list[dict]]:
    """Group conversations into Today, Yesterday, and Previous buckets."""
    groups: dict[str, list[dict]] = {"Today": [], "Yesterday": [], "Previous": []}
    today = datetime.now().astimezone().date()
    yesterday = today - timedelta(days=1)

    for conv in conversations:
        ts = conv.get("updated_at") or conv.get("created_at") or ""
        bucket = "Previous"
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().date()
            if dt == today:
                bucket = "Today"
            elif dt == yesterday:
                bucket = "Yesterday"
        except Exception:
            pass
        groups[bucket].append(conv)

    return groups


def get_display_title(conv: dict) -> str:
    """Return user-renamed title (session override) or backend conversation title."""
    overrides = st.session_state.get("custom_titles", {})
    return overrides.get(conv["conversation_id"], conv.get("title") or "New conversation")


def copy_to_clipboard_widget(text: str) -> None:
    """Render a zero-height script that copies text to the user's clipboard."""
    escaped = json.dumps(text)
    components.html(
        f"""
        <script>
        (function() {{
            const text = {escaped};
            if (navigator.clipboard && navigator.clipboard.writeText) {{
                navigator.clipboard.writeText(text).catch(() => {{}});
            }}
        }})();
        </script>
        """,
        height=0,
    )


# ---------------- DIALOGS ----------------
@st.dialog("Rename Conversation")
def rename_conversation_dialog(cid: str, current_title: str) -> None:
    st.caption("Update the display title for this conversation in your current session.")
    new_title = st.text_input("Title", value=current_title, max_chars=80)
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Cancel", use_container_width=True):
            st.rerun()
    with col2:
        if st.button("Save", type="primary", use_container_width=True):
            cleaned = new_title.strip()
            if cleaned:
                st.session_state.setdefault("custom_titles", {})[cid] = cleaned
                st.toast("Conversation renamed")
            st.rerun()


@st.dialog("Manage Conversation")
def manage_conversation_dialog(
    cid: str,
    current_title: str,
    api_delete_fn: Callable[[str], dict],
) -> None:
    st.caption("Rename this conversation for your current session or delete it permanently.")
    new_title = st.text_input("Title", value=current_title, max_chars=80)
    col1, col2, col3 = st.columns([1.2, 1.4, 1.4], gap="small")
    with col1:
        if st.button("Cancel", use_container_width=True):
            st.rerun()
    with col2:
        if st.button("Delete", use_container_width=True):
            try:
                api_delete_fn(f"/conversations/{cid}")
                if st.session_state.active_conversation_id == cid:
                    st.session_state.active_conversation_id = None
                st.toast("Conversation deleted")
            except Exception as exc:
                st.error(f"Delete failed: {exc}")
            st.rerun()
    with col3:
        if st.button("Save", type="primary", use_container_width=True):
            cleaned = new_title.strip()
            if cleaned:
                st.session_state.setdefault("custom_titles", {})[cid] = cleaned
                st.toast("Conversation renamed")
            st.rerun()


@st.dialog("Settings & Profile")
def settings_dialog() -> None:
    st.markdown("**Appearance**")
    current_theme = st.session_state.get("theme", "dark")
    chosen_theme = st.segmented_control(
        "Theme",
        options=["dark", "light"],
        default=current_theme,
        format_func=lambda v: "Dark" if v == "dark" else "Light",
        label_visibility="collapsed",
        key="theme_selector",
    )
    if chosen_theme and chosen_theme != current_theme:
        st.session_state.theme = chosen_theme
        st.rerun()

    st.divider()
    st.markdown("**Workspace**")
    st.caption("LangGraph · LlamaIndex · ChromaDB")
    avatar_uri = get_user_avatar_uri()
    avatar_img = f'<img src="{avatar_uri}" alt="User avatar" />' if avatar_uri else "RP"
    st.markdown(
        f"""
        <div class="pp-profile-row">
            <div class="pp-avatar">{avatar_img}</div>
            <div>
                <div style="font-size:0.82rem;font-weight:600;">Researcher</div>
                <div style="font-size:0.7rem;opacity:0.65;">Local Workspace</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.dialog("Attach Research Papers")
def attach_pdfs_dialog(
    api_url: str,
    engine_online: bool,
    upload_fn: Callable[[list[tuple[str, bytes]]], list[dict]] | None = None,
) -> None:
    st.caption("Upload one or more PDFs to index into your PaperPilot knowledge base.")
    uploaded_files = st.file_uploader(
        "Select PDF files",
        type=["pdf"],
        accept_multiple_files=True,
        label_visibility="collapsed",
        key="composer_pdf_uploader",
    )
    if st.button(
        "Index Selected PDFs",
        type="primary",
        use_container_width=True,
        disabled=not uploaded_files,
    ):
        if not engine_online:
            st.error("Research engine is offline.")
            return
        with st.status(f"Indexing {len(uploaded_files)} PDF(s)...", expanded=True) as up_status:
            try:
                if upload_fn is not None:
                    outcomes = upload_fn([(uf.name, uf.getvalue()) for uf in uploaded_files])
                else:
                    payload = [
                        ("files", (uf.name, uf.getvalue(), "application/pdf"))
                        for uf in uploaded_files
                    ]
                    res = requests.post(f"{api_url}/documents/upload", files=payload, timeout=180)
                    res.raise_for_status()
                    outcomes = res.json().get("results", [])
                has_err = False
                for item in outcomes:
                    if item["status"] == "indexed":
                        st.write(f"Indexed: {item['message']}")
                    elif item["status"] == "duplicate":
                        st.write(f"Already indexed: {item['message']}")
                    else:
                        has_err = True
                        st.write(f"Error ({item['file_name']}): {item['message']}")
                up_status.update(
                    label="Indexing complete" if not has_err else "Completed with warnings",
                    state="complete",
                    expanded=True,
                )
                st.rerun()
            except Exception as exc:
                up_status.update(label="Upload failed", state="error")
                st.error(f"Upload failed: {exc}")


@st.dialog("Delete Document")
def confirm_delete_document(doc_id: str, file_name: str, api_delete_fn: Callable[[str], dict]) -> None:
    st.write(f"Remove **{file_name}** from PaperPilot?")
    st.caption("This permanently deletes the stored PDF, its ChromaDB vectors, and its BM25 index entries.")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Cancel", use_container_width=True):
            st.rerun()
    with col2:
        if st.button("Delete", type="primary", use_container_width=True):
            try:
                api_delete_fn(f"/documents/{doc_id}")
                st.toast(f"Deleted '{file_name}'")
            except Exception as exc:
                st.error(f"Failed to delete: {exc}")
            st.rerun()


@st.dialog("Clear Document Library")
def confirm_clear_all_documents(doc_count: int, api_delete_fn: Callable[[str], dict]) -> None:
    st.warning(f"Delete all **{doc_count}** uploaded documents?")
    st.caption("All stored PDFs, ChromaDB vectors, and BM25 index entries will be permanently removed.")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Cancel", use_container_width=True):
            st.rerun()
    with col2:
        if st.button("Delete All", type="primary", use_container_width=True):
            try:
                api_delete_fn("/documents")
                st.toast("Cleared all documents")
            except Exception as exc:
                st.error(f"Failed to clear documents: {exc}")
            st.rerun()


# ---------------- SIDEBAR ----------------
def render_sidebar(
    *,
    engine_online: bool,
    conversations: list[dict],
    documents: list[dict],
    api_post_fn: Callable[[str, dict | None], dict],
    api_delete_fn: Callable[[str], dict],
) -> None:
    """Render the collapsible left sidebar."""
    with st.sidebar:
        # Brand header
        logo_uri = get_logo_uri()
        logo_html = f'<img src="{logo_uri}" alt="PaperPilot" />' if logo_uri else "PP"
        st.markdown(
            f"""
            <div class="pp-brand">
                <div class="pp-brand-icon">{logo_html}</div>
                <div>
                    <div class="pp-brand-name">PaperPilot</div>
                    <div class="pp-brand-tag">Agentic Research Assistant</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # New Chat CTA
        if st.button("+ New Chat", use_container_width=True, type="primary"):
            if engine_online:
                try:
                    created = api_post_fn("/conversations", {"title": "New conversation"})
                    st.session_state.active_conversation_id = created["conversation_id"]
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not create chat: {exc}")
            else:
                st.error("Research engine is offline.")

        # Search conversations
        search_query = st.text_input(
            "Search conversations",
            placeholder="Search conversations...",
            label_visibility="collapsed",
            key="sidebar_conv_search",
        ).strip().lower()

        filtered_convs = [
            c
            for c in conversations
            if not search_query or search_query in get_display_title(c).lower()
        ]

        if not filtered_convs:
            st.caption("No matching conversations." if search_query else "No conversations yet.")
        else:
            grouped = group_conversations_by_date(filtered_convs)
            for group_name in ("Today", "Yesterday", "Previous"):
                items = grouped[group_name]
                if not items:
                    continue
                st.markdown(f'<div class="pp-sidebar-group">{group_name}</div>', unsafe_allow_html=True)
                for conv in items:
                    cid = conv["conversation_id"]
                    is_active = cid == st.session_state.active_conversation_id
                    title = get_display_title(conv)
                    display_title = (title[:24] + "...") if len(title) > 24 else title

                    row_ctx = (
                        st.container(key=f"pp_conv_active_{cid}")
                        if is_active
                        else st.container()
                    )
                    with row_ctx:
                        c_col, act_col = st.columns([5.0, 1.2], gap="small", vertical_alignment="center")
                        with c_col:
                            if st.button(
                                display_title,
                                key=f"conv_{cid}",
                                use_container_width=True,
                                type="secondary",
                                help=title,
                            ):
                                st.session_state.active_conversation_id = cid
                                st.rerun()
                        with act_col:
                            with st.container(key=f"pp_conv_menu_{cid}"):
                                if st.button("⋯", key=f"menu_conv_{cid}", use_container_width=True, help="Rename or delete conversation"):
                                    manage_conversation_dialog(cid, title, api_delete_fn)

        st.divider()

        # Knowledge Base / Document Library
        with st.expander(f"Document Library ({len(documents)})", expanded=False):
            if not documents:
                st.caption("No PDFs indexed yet. Attach papers from the message composer.")
            else:
                for doc in documents:
                    doc_id = doc["doc_id"]
                    d_col1, d_col2 = st.columns([5.0, 1.2], gap="small", vertical_alignment="center")
                    with d_col1:
                        safe_name = html.escape(doc["file_name"])
                        st.markdown(
                            f"""
                            <div class="pp-doc-item">
                                <div class="pp-doc-name" title="{safe_name}">{safe_name}</div>
                                <div class="pp-doc-meta">{doc['page_count']}p · {doc['chunk_count']} chunks · {format_timestamp(doc['uploaded_at'])}</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with d_col2:
                        if st.button("×", key=f"del_doc_{doc_id}", use_container_width=True, help=f"Delete {doc['file_name']}"):
                            confirm_delete_document(doc_id, doc["file_name"], api_delete_fn)

                if st.button("Clear All Documents", use_container_width=True):
                    confirm_clear_all_documents(len(documents), api_delete_fn)

        # Bottom Settings & Profile
        dot_cls = "pp-dot-online" if engine_online else "pp-dot-offline"
        status_txt = f"Engine online · {len(documents)} PDFs" if engine_online else "Engine offline"
        st.markdown(
            f'<div class="pp-status-pill"><span class="{dot_cls}"></span><span>{status_txt}</span></div>',
            unsafe_allow_html=True,
        )

        if st.button("Settings & Profile", key="open_settings_dialog", use_container_width=True):
            settings_dialog()


# ---------------- MAIN HEADER ----------------
def render_header(
    *,
    title: str,
    mode_label: str,
) -> None:
    """Render the compact, unobtrusive main chat header."""
    safe_title = html.escape(title)
    safe_mode = html.escape(mode_label)
    st.markdown(
        f"""
        <div class="pp-header">
            <div class="pp-header-left">
                <span class="pp-header-title">{safe_title}</span>
            </div>
            <div class="pp-header-badges">
                <span class="pp-badge pp-badge-accent">{safe_mode}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------- EMPTY STATE ----------------
def render_empty_state(documents: list[dict]) -> str | None:
    """Render a minimal welcome screen with starter prompts. Returns clicked prompt if any."""
    hint = (
        "Ask questions across your indexed papers, run Deep Research, or compare methodologies with page-level citations."
        if documents
        else "Attach PDF research papers below to build your knowledge base, or start with a general research query."
    )
    logo_uri = get_logo_uri()
    logo_html = f'<img src="{logo_uri}" alt="PaperPilot" />' if logo_uri else "PP"
    st.markdown(
        f"""
        <div class="pp-empty">
            <div class="pp-empty-mark">{logo_html}</div>
            <h1>What are we researching today?</h1>
            <p>{html.escape(hint)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    suggestions = (
        [
            "Summarize the core methodology and findings of the uploaded papers",
            "Compare the experimental setups and datasets across papers",
            "What are the key limitations and future directions mentioned?",
        ]
        if documents
        else [
            "Explain Retrieval-Augmented Generation with hybrid search",
            "Compare cross-encoder reranking vs. bi-encoder retrieval",
            "How do agentic RAG workflows verify citation accuracy?",
        ]
    )

    with st.container(key="pp_starter_list"):
        for idx, prompt_text in enumerate(suggestions):
            if st.button(prompt_text, key=f"starter_prompt_{idx}", use_container_width=True):
                return prompt_text
    return None


# ---------------- SOURCES & CITATIONS ----------------
def render_sources(
    sources: list[dict] | None,
    web_sources: list[dict] | None,
    citation_audit: dict | None = None,
) -> None:
    """Render expandable document evidence, web sources, and citation verification."""
    if sources:
        with st.expander(f"Document Evidence ({len(sources)})", expanded=False):
            for idx, source in enumerate(sources, start=1):
                metadata = source.get("metadata", {})
                filename = html.escape(str(source.get("source") or metadata.get("file_name", "Unknown")))
                page = html.escape(str(source.get("page") or metadata.get("page_number", "N/A")))
                score = source.get("score")
                score_html = (
                    f'<span class="pp-source-score">Relevance {score:.2f}</span>'
                    if isinstance(score, (int, float))
                    else ""
                )
                snippet = (source.get("text") or "").strip()
                snippet_preview = html.escape(snippet[:280] + ("..." if len(snippet) > 280 else ""))
                st.markdown(
                    f"""
                    <div class="pp-source-card">
                        <div class="pp-source-head">
                            <span>[{idx}] {filename} · Page {page}</span>
                            {score_html}
                        </div>
                        <div class="pp-source-snippet">{snippet_preview}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    if web_sources:
        with st.expander(f"Web Sources ({len(web_sources)})", expanded=False):
            for idx, source in enumerate(web_sources, start=1):
                title = source.get("title") or "Web Source"
                url = source.get("url") or ""
                if url:
                    st.markdown(f"{idx}. [{title}]({url})")
                else:
                    st.markdown(f"{idx}. {title}")

    if citation_audit and citation_audit.get("total_citations"):
        verified = citation_audit.get("verified_citations", 0)
        total = citation_audit.get("total_citations", 0)
        st.caption(f"Citation check: {verified}/{total} citations verified against retrieved context")


# ---------------- AGENT ACTIVITY ----------------
def render_agent_activity_history(events: list[dict]) -> None:
    """Render collapsed-by-default agent execution steps for a completed response."""
    if not events:
        return
    with st.expander(f"Research activity ({len(events)} steps)", expanded=False):
        for ev in events:
            msg = html.escape(ev.get("message", ""))
            detail = ev.get("detail")
            route = ev.get("route")
            parts = [msg]
            if route and ev.get("node") == "router":
                parts.append(f"({html.escape(route)})")
            if detail:
                parts.append(f"— {html.escape(detail)}")
            st.markdown(
                f'<div class="pp-activity-step"><span class="pp-activity-dot"></span><span>{" ".join(parts)}</span></div>',
                unsafe_allow_html=True,
            )


# ---------------- MESSAGE ACTIONS ----------------
def render_message_actions(
    *,
    message: dict,
    msg_index: int,
) -> None:
    """Render subtle Copy and Feedback actions beneath assistant messages."""
    mid = message.get("message_id") or f"idx_{msg_index}"
    feedback_map = st.session_state.setdefault("message_feedback", {})
    current_fb = feedback_map.get(mid)

    with st.container(key=f"pp_action_row_{mid}_{msg_index}", horizontal=True, gap="small"):
        if st.button("Copy", key=f"copy_{mid}_{msg_index}", width="content", help="Copy response"):
            copy_to_clipboard_widget(message.get("content", ""))
            st.toast("Copied response to clipboard")

        up_label = "Helpful ✓" if current_fb == "up" else "Good"
        if st.button(up_label, key=f"up_{mid}_{msg_index}", width="content", help="Helpful response"):
            feedback_map[mid] = None if current_fb == "up" else "up"
            st.toast("Feedback recorded")
            st.rerun()

        dn_label = "Poor ✓" if current_fb == "down" else "Poor"
        if st.button(dn_label, key=f"dn_{mid}_{msg_index}", width="content", help="Needs improvement"):
            feedback_map[mid] = None if current_fb == "down" else "down"
            st.toast("Feedback recorded")
            st.rerun()
