"""PDF -> chunks -> embeddings -> persistent ChromaDB. Run once, not on every start."""
import logging

import chromadb
import pymupdf
from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.vector_stores.chroma import ChromaVectorStore

from .config import (
    CHROMA_DIR, CHUNK_OVERLAP, CHUNK_SIZE, COLLECTION_NAME,
    DATA_DIR, MIN_PAGE_CHARS, NODES_PATH,
)
from . import retrieval

log = logging.getLogger(__name__)


def load_pdf_documents(data_dir=DATA_DIR) -> list[Document]:
    """One Document per PDF page, with file/page metadata for citations."""
    documents: list[Document] = []
    for pdf_path in sorted(data_dir.glob("*.pdf")):
        pdf = pymupdf.open(pdf_path)
        for page_number, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()
            if len(text) < MIN_PAGE_CHARS:
                log.warning("Extraction warning (short/empty page): %s p.%d", pdf_path.name, page_number)
                continue
            documents.append(
                Document(
                    text=text,
                    metadata={
                        "file_name": pdf_path.name,
                        "page_number": page_number,
                        "page_label": str(page_number),
                    },
                )
            )
        pdf.close()
    return documents


def build_index() -> dict:
    """Rebuild the whole knowledge base from the PDFs in DATA_DIR."""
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

    # BM25 needs the same nodes (same IDs) in memory, so persist them next to Chroma.
    with open(NODES_PATH, "w", encoding="utf-8") as f:
        for node in nodes:
            f.write(node.to_json().replace("\n", " ") + "\n")

    retrieval.reset_caches()
    stats = {
        "pdfs": len({d.metadata["file_name"] for d in documents}),
        "pages": len(documents),
        "chunks": len(nodes),
        "vectors": collection.count(),
    }
    log.info("Knowledge base built: %s", stats)
    return stats
