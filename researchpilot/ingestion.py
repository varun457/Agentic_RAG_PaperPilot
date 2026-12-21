"""PDF -> chunks -> embeddings -> persistent ChromaDB + synchronized BM25 nodes."""
import hashlib
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

import chromadb
import pymupdf
from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import TextNode
from llama_index.vector_stores.chroma import ChromaVectorStore

from . import retrieval, storage
from .config import (
    CHROMA_DIR, CHUNK_OVERLAP, CHUNK_SIZE, COLLECTION_NAME,
    DATA_DIR, MIN_PAGE_CHARS, NODES_PATH, UPLOAD_DIR,
)

log = logging.getLogger(__name__)


def _sanitize_filename(filename: str) -> str:
    name = Path(filename).name.strip()
    return name or "document.pdf"


def validate_pdf_bytes(file_name: str, content: bytes) -> None:
    """Validate extension, non-empty payload, and PDF signature."""
    if not file_name.lower().endswith(".pdf"):
        raise ValueError(f"Unsupported file type for '{file_name}'. Only PDF files are allowed.")
    if not content:
        raise ValueError(f"Uploaded file '{file_name}' is empty.")
    if b"%PDF" not in content[:1024]:
        raise ValueError(f"'{file_name}' is not a valid PDF file.")


def load_pdf_file(
    pdf_path: Path,
    file_name: str | None = None,
    doc_id: str | None = None,
) -> tuple[list[Document], int]:
    """Extract one Document per extractable PDF page, returning (documents, total_pages)."""
    display_name = file_name or pdf_path.name
    documents: list[Document] = []
    try:
        pdf = pymupdf.open(pdf_path)
    except Exception as exc:
        raise ValueError(f"Failed to open PDF '{display_name}': {exc}") from exc

    try:
        total_pages = len(pdf)
        for page_number, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()
            if len(text) < MIN_PAGE_CHARS:
                log.warning("Extraction warning (short/empty page): %s p.%d", display_name, page_number)
                continue
            metadata: dict[str, Any] = {
                "file_name": display_name,
                "page_number": page_number,
                "page_label": str(page_number),
            }
            if doc_id is not None:
                metadata["paper_id"] = doc_id
            documents.append(Document(text=text, metadata=metadata))
    finally:
        pdf.close()

    return documents, total_pages


def load_pdf_documents(data_dir: Path = DATA_DIR) -> list[Document]:
    """One Document per PDF page across all PDFs in data_dir (used by CLI ingest)."""
    documents: list[Document] = []
    for pdf_path in sorted(data_dir.glob("*.pdf")):
        docs, _ = load_pdf_file(pdf_path)
        documents.extend(docs)
    return documents


def _read_persisted_nodes() -> list[TextNode]:
    if not NODES_PATH.exists() or NODES_PATH.stat().st_size == 0:
        return []
    with open(NODES_PATH, encoding="utf-8") as f:
        return [TextNode.from_json(line) for line in f if line.strip()]


def _write_persisted_nodes(nodes: list[TextNode]) -> None:
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    if not nodes:
        if NODES_PATH.exists():
            NODES_PATH.unlink()
        return
    fd, tmp_path = tempfile.mkstemp(dir=str(CHROMA_DIR), prefix="nodes_", suffix=".jsonl.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for node in nodes:
                f.write(node.to_json().replace("\n", " ") + "\n")
        os.replace(tmp_path, NODES_PATH)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _append_persisted_nodes(new_nodes: list[TextNode]) -> None:
    existing = _read_persisted_nodes()
    _write_persisted_nodes(existing + new_nodes)


def ingest_pdf_bytes(file_name: str, content: bytes) -> dict[str, Any]:
    """Validate, store, chunk, embed, and index a single uploaded PDF into ChromaDB & BM25."""
    safe_name = _sanitize_filename(file_name)
    validate_pdf_bytes(safe_name, content)

    file_hash = hashlib.sha256(content).hexdigest()
    existing = storage.get_document_by_hash(file_hash)
    if existing:
        return {
            "status": "duplicate",
            "message": f"'{safe_name}' is already indexed as '{existing['file_name']}'.",
            "document": existing,
        }

    doc_id = str(uuid.uuid4())
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_path = UPLOAD_DIR / f"{doc_id}.pdf"
    stored_path.write_bytes(content)

    chroma_inserted = False
    try:
        documents, total_pages = load_pdf_file(stored_path, file_name=safe_name, doc_id=doc_id)
        if not documents:
            raise ValueError(
                f"No extractable text found in '{safe_name}' (pages may be scanned images or empty)."
            )

        splitter = SentenceSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
        nodes = splitter.get_nodes_from_documents(documents)
        for node in nodes:
            node.metadata["paper_id"] = doc_id
            node.metadata["file_name"] = safe_name

        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        collection = client.get_or_create_collection(name=COLLECTION_NAME)
        vector_store = ChromaVectorStore(chroma_collection=collection)
        index = VectorStoreIndex.from_vector_store(
            vector_store,
            embed_model=retrieval.get_embed_model(),
        )
        index.insert_nodes(nodes)
        chroma_inserted = True

        _append_persisted_nodes(nodes)

        doc_record = storage.add_document(
            doc_id=doc_id,
            file_name=safe_name,
            file_hash=file_hash,
            stored_path=str(stored_path),
            page_count=total_pages,
            chunk_count=len(nodes),
            status="indexed",
        )
        retrieval.reset_caches()

        log.info(
            "Indexed uploaded PDF %s (doc_id=%s, pages=%d, chunks=%d)",
            safe_name, doc_id, total_pages, len(nodes),
        )
        return {
            "status": "indexed",
            "message": f"Successfully indexed '{safe_name}' ({total_pages} pages, {len(nodes)} chunks).",
            "document": doc_record,
        }
    except Exception:
        if chroma_inserted:
            try:
                client = chromadb.PersistentClient(path=str(CHROMA_DIR))
                collection = client.get_collection(name=COLLECTION_NAME)
                collection.delete(where={"paper_id": doc_id})
            except Exception as cleanup_exc:
                log.warning("Failed to rollback ChromaDB vectors for %s: %s", doc_id, cleanup_exc)
        if stored_path.exists():
            stored_path.unlink()
        raise


def delete_document(doc_id: str) -> bool:
    """Remove a single document's PDF, ChromaDB vectors, BM25 nodes, and SQLite metadata."""
    doc = storage.get_document(doc_id)
    if not doc:
        return False

    persisted = _read_persisted_nodes()
    node_ids_to_delete = [
        node.node_id for node in persisted
        if node.metadata.get("paper_id") == doc_id
    ]
    remaining_nodes = [
        node for node in persisted
        if node.metadata.get("paper_id") != doc_id
    ]

    if CHROMA_DIR.exists():
        try:
            client = chromadb.PersistentClient(path=str(CHROMA_DIR))
            collection = client.get_collection(name=COLLECTION_NAME)
            if node_ids_to_delete:
                collection.delete(ids=node_ids_to_delete)
            collection.delete(where={"paper_id": doc_id})
        except Exception as exc:
            log.warning("ChromaDB deletion warning for %s: %s", doc_id, exc)

    _write_persisted_nodes(remaining_nodes)

    stored_path = Path(doc["stored_path"])
    if stored_path.exists():
        stored_path.unlink()

    storage.delete_document_record(doc_id)
    retrieval.reset_caches()
    log.info("Deleted document %s (%s)", doc["file_name"], doc_id)
    return True


def delete_all_documents() -> int:
    """Remove all uploaded documents, ChromaDB vectors, BM25 nodes, and SQLite metadata."""
    docs = storage.list_documents()

    if CHROMA_DIR.exists():
        try:
            client = chromadb.PersistentClient(path=str(CHROMA_DIR))
            client.delete_collection(name=COLLECTION_NAME)
        except Exception:
            pass

    _write_persisted_nodes([])

    for doc in docs:
        stored_path = Path(doc["stored_path"])
        if stored_path.exists():
            stored_path.unlink()

    if UPLOAD_DIR.exists():
        for pdf_file in UPLOAD_DIR.glob("*.pdf"):
            pdf_file.unlink(missing_ok=True)

    count = storage.delete_all_document_records()
    retrieval.reset_caches()
    log.info("Deleted all documents (%d removed)", count)
    return count


def build_index() -> dict:
    """Rebuild the whole knowledge base from the PDFs in DATA_DIR (CLI helper)."""
    documents = load_pdf_documents()
    if not documents:
        raise FileNotFoundError(f"No extractable PDFs found in {DATA_DIR}. Add PDFs there first.")

    splitter = SentenceSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    nodes = splitter.get_nodes_from_documents(documents)

    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(name=COLLECTION_NAME)

    VectorStoreIndex(
        nodes,
        storage_context=StorageContext.from_defaults(
            vector_store=ChromaVectorStore(chroma_collection=collection)
        ),
        embed_model=retrieval.get_embed_model(),
        show_progress=True,
    )

    _write_persisted_nodes(nodes)
    retrieval.reset_caches()
    stats = {
        "pdfs": len({d.metadata["file_name"] for d in documents}),
        "pages": len(documents),
        "chunks": len(nodes),
        "vectors": collection.count(),
    }
    log.info("Knowledge base built: %s", stats)
    return stats
