"""Central configuration: paths, model names, tunables. Everything reads from here."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

# ---- Paths (relative to project root / working directory) ----
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(DATA_DIR / "uploads")))
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", "chroma_db"))
NODES_PATH = CHROMA_DIR / "nodes.jsonl"  # chunks saved for BM25 (it needs them in memory)
DB_PATH = Path(os.getenv("DB_PATH", "researchpilot.db"))
COLLECTION_NAME = "researchpilot_documents"

# ---- Models ----
EMBED_MODEL_NAME = "BAAI/bge-small-en-v1.5"
RERANKER_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# ---- Chunking / retrieval ----
CHUNK_SIZE = 512
CHUNK_OVERLAP = 80
RETRIEVAL_TOP_K = 10
RRF_K = 60
MAX_RETRIES = 2
MIN_PAGE_CHARS = 100  # pages with less text are skipped (likely scans/blank)

# ---- LLM ----
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq")
MODEL_CONFIG = {
    "groq": {"model": "openai/gpt-oss-120b", "api_key_env": "GROQ_API_KEY"},
    "google_genai": {"model": "gemini-3.5-flash-lite", "api_key_env": "GOOGLE_API_KEY"},
    "openai": {"model": "gpt-4o-mini", "api_key_env": "OPENAI_API_KEY"},
}

# ---- API ----
API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "8002"))
