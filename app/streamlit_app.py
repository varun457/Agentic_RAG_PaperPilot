"""PaperPilot AI: Streamlit front-end. Talks to the FastAPI engine over HTTP."""
import json
import os
import uuid
from datetime import datetime

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
API_URL = os.getenv("API_URL", "http://127.0.0.1:8002")

# ---------------- PAGE CONFIG ----------------
st.set_page_config(page_title="PaperPilot AI", page_icon="📚", layout="wide")

st.markdown("""
<style>
    .stApp { background-color: #0e1117; }
    [data-testid="stSidebar"] { background-color: #151922; border-right: 1px solid #292f3a; }
    .main-title { font-size: 2.1rem; font-weight: 700; letter-spacing: -1px; margin-bottom: 0; }
    .subtitle { color: #9299a6; font-size: 0.95rem; margin-bottom: 25px; }
    .chat-empty { text-align: center; padding-top: 100px; }
    .chat-empty h2 { font-size: 2rem; font-weight: 600; }
    .chat-empty p { color: #9299a6; }
    .stChatMessage { border-radius: 14px; }
    div[data-testid="stStatusWidget"] { border-radius: 12px; }
    button[kind="secondary"] { border-radius: 10px; }
</style>
""", unsafe_allow_html=True)


# ---------------- SESSION STATE ----------------
def _blank_chat():
    return {"title": "New conversation", "messages": [],
            "created": datetime.now().strftime("%d %b %H:%M")}


if "chats" not in st.session_state:
    chat_id = str(uuid.uuid4())
    st.session_state.chats = {chat_id: _blank_chat()}
    st.session_state.active_chat = chat_id

if "active_chat" not in st.session_state:
    st.session_state.active_chat = list(st.session_state.chats)[0]


def current_chat():
    return st.session_state.chats[st.session_state.active_chat]


def new_chat():
    chat_id = str(uuid.uuid4())
    st.session_state.chats[chat_id] = _blank_chat()
    st.session_state.active_chat = chat_id


def render_sources(sources, web_sources):
    if sources:
        with st.expander("📄 Document Evidence"):
            for source in sources:
                metadata = source.get("metadata", {})
                filename = source.get("source") or metadata.get("file_name", "Unknown")
                page = source.get("page") or metadata.get("page_number", "N/A")
                st.markdown(f"**{filename}** — Page {page}")
    if web_sources:
        with st.expander("🌐 Web Sources"):
            for source in web_sources:
                st.markdown(f"[{source.get('title', 'Web Source')}]({source.get('url', '')})")


# ---------------- SIDEBAR ----------------
with st.sidebar:
    st.markdown("## 📚 PaperPilot AI")
    st.caption("Your intelligent research workspace")
    st.divider()

    if st.button("＋  New Chat", use_container_width=True):
        new_chat()
        st.rerun()

    st.markdown("### Recent Conversations")
    for chat_id, chat_item in reversed(list(st.session_state.chats.items())):
        title = chat_item["title"]
        if len(title) > 27:
            title = title[:27] + "..."
        if st.button(f"💬  {title}", key=f"chat_{chat_id}", use_container_width=True):
            st.session_state.active_chat = chat_id
            st.rerun()

    st.divider()
    st.markdown("### Research Settings")
    research_mode = st.selectbox("Research mode", ["Standard Q&A", "Paper Comparison"])
    st.divider()

    try:
        health = requests.get(f"{API_URL}/health", timeout=3)
        if health.status_code == 200:
            st.success("● Research Engine Online")
            if not health.json().get("index_ready", True):
                st.warning("Knowledge base is empty. Run the ingest step (see README).")
        else:
            st.error("Research Engine Error")
    except requests.exceptions.RequestException:
        st.error("● Research Engine Offline")

    st.divider()
    st.caption("Powered by LangGraph · LlamaIndex · ChromaDB")


# ---------------- MAIN CHAT ----------------
st.markdown('<div class="main-title">PaperPilot AI</div>', unsafe_allow_html=True)
st.markdown('<div class="subtitle">Your personal AI-powered research companion.</div>',
            unsafe_allow_html=True)

chat = current_chat()

if not chat["messages"]:
    st.markdown("""
    <div class="chat-empty">
        <h2>What are we researching today?</h2>
        <p>Ask questions, explore research papers, or generate detailed reports.</p>
    </div>
    """, unsafe_allow_html=True)

for message in chat["messages"]:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        render_sources(message.get("sources"), message.get("web_sources"))

# ---------------- INPUT CONTROLS ----------------
st.divider()
deep_research = st.toggle(
    "🔬 Deep Research", value=False,
    help="Generate a detailed research analysis instead of a concise answer.",
)
question = st.chat_input("Ask PaperPilot anything about your research...")

# ---------------- PROCESS QUESTION ----------------
if question:
    chat = current_chat()
    if chat["title"] == "New conversation":
        chat["title"] = question[:35]

    chat["messages"].append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    selected_mode = "Deep Research" if deep_research else research_mode

    with st.chat_message("assistant"):
        try:
            answer, sources, web_sources = None, [], []

            with st.status("PaperPilot is analysing your question...", expanded=True) as status:
                response = requests.post(
                    f"{API_URL}/ask-stream",
                    json={"question": question, "mode": selected_mode},
                    stream=True,
                    timeout=300,
                )
                response.raise_for_status()

                for line in response.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    event = json.loads(line)

                    if event["type"] == "status":
                        if event.get("route"):
                            st.write(f"🎯 **Identified route:** {event['route']}")
                        st.write(f"⚙️ {event['message']}")
                    elif event["type"] == "error":
                        raise RuntimeError(event["message"])
                    elif event["type"] == "complete":
                        answer = event.get("answer")
                        sources = event.get("sources", [])
                        web_sources = event.get("web_sources", [])

                if answer is None:
                    raise RuntimeError("No final response received from the API.")

                status.update(label="Research completed successfully!",
                              state="complete", expanded=False)

            st.markdown(answer)
            render_sources(sources, web_sources)

            chat["messages"].append({
                "role": "assistant", "content": answer,
                "sources": sources, "web_sources": web_sources,
            })

        except Exception as e:
            st.error(f"Research request failed: {e}")
