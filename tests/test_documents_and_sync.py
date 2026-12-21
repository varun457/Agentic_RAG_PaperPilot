"""Integration tests for empty startup, dynamic PDF ingestion, duplicate handling, and ChromaDB/BM25 sync."""
import os
import tempfile
import unittest
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient


def _make_pdf_bytes(title: str, body: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), f"{title}\n\n{body}")
    data = doc.tobytes()
    doc.close()
    return data


class TestDocumentLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)

        # Patch config/module paths to isolated temp directory
        from researchpilot import config, ingestion, retrieval, storage

        self.orig = {
            "DATA_DIR": config.DATA_DIR,
            "UPLOAD_DIR": config.UPLOAD_DIR,
            "CHROMA_DIR": config.CHROMA_DIR,
            "NODES_PATH": config.NODES_PATH,
            "DB_PATH": config.DB_PATH,
        }
        data_dir = root / "data"
        upload_dir = data_dir / "uploads"
        chroma_dir = root / "chroma_db"
        nodes_path = chroma_dir / "nodes.jsonl"
        db_path = root / "researchpilot.db"

        for mod in (config, ingestion, retrieval, storage):
            if hasattr(mod, "DATA_DIR"):
                mod.DATA_DIR = data_dir
            if hasattr(mod, "UPLOAD_DIR"):
                mod.UPLOAD_DIR = upload_dir
            if hasattr(mod, "CHROMA_DIR"):
                mod.CHROMA_DIR = chroma_dir
            if hasattr(mod, "NODES_PATH"):
                mod.NODES_PATH = nodes_path
            if hasattr(mod, "DB_PATH"):
                mod.DB_PATH = db_path

        # Patch default argument on storage functions by wrapping init_db
        self._orig_init_db = storage.init_db
        self._orig_get_conn = storage.get_connection
        storage.init_db = lambda db_path=db_path: self._orig_init_db(db_path)

        def _patched_conn(p=db_path):
            return self._orig_get_conn(db_path)

        storage.get_connection = _patched_conn
        retrieval.reset_caches()
        storage.init_db(db_path)

        from researchpilot.api import app
        self.client = TestClient(app)

    def tearDown(self):
        from researchpilot import config, ingestion, retrieval, storage

        storage.init_db = self._orig_init_db
        storage.get_connection = self._orig_get_conn
        for mod in (config, ingestion, retrieval, storage):
            for k, v in self.orig.items():
                if hasattr(mod, k):
                    setattr(mod, k, v)
        retrieval.reset_caches()
        self.tmp.cleanup()

    def test_empty_start_upload_duplicate_invalid_and_delete_sync(self):
        from researchpilot import retrieval

        # 1. Starts empty
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertFalse(health.json()["index_ready"])
        self.assertEqual(health.json()["document_count"], 0)
        self.assertEqual(retrieval.hybrid_retrieval("anything"), [])

        # 2. Upload two valid PDFs + one invalid txt + one corrupt pdf
        pdf_alpha = _make_pdf_bytes(
            "Quantum Annealing Paper",
            "Quantum annealing uses quantum fluctuations to solve combinatorial optimization problems "
            "across Ising spin glass landscapes with transverse magnetic fields and adiabatic evolution."
        )
        pdf_beta = _make_pdf_bytes(
            "Sparse Transformer Paper",
            "Sparse attention mechanisms reduce quadratic transformer complexity to linear scaling "
            "using block-sparse routing patterns and learned token clustering across long sequences."
        )

        resp = self.client.post(
            "/documents/upload",
            files=[
                ("files", ("alpha.pdf", pdf_alpha, "application/pdf")),
                ("files", ("beta.pdf", pdf_beta, "application/pdf")),
                ("files", ("notes.txt", b"hello world", "text/plain")),
                ("files", ("corrupt.pdf", b"not a pdf", "application/pdf")),
            ],
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        statuses = {r["file_name"]: r["status"] for r in body["results"]}
        self.assertEqual(statuses["alpha.pdf"], "indexed")
        self.assertEqual(statuses["beta.pdf"], "indexed")
        self.assertEqual(statuses["notes.txt"], "error")
        self.assertEqual(statuses["corrupt.pdf"], "error")
        self.assertTrue(body["index_ready"])
        self.assertEqual(len(body["documents"]), 2)

        # 3. Duplicate upload is rejected cleanly
        dup_resp = self.client.post(
            "/documents/upload",
            files=[("files", ("alpha_copy.pdf", pdf_alpha, "application/pdf"))],
        )
        self.assertEqual(dup_resp.status_code, 200)
        self.assertEqual(dup_resp.json()["results"][0]["status"], "duplicate")
        self.assertEqual(len(self.client.get("/documents").json()["documents"]), 2)

        # 4. Both ChromaDB and BM25 find newly uploaded docs immediately
        alpha_hits = retrieval.hybrid_retrieval("quantum annealing Ising")
        self.assertTrue(any(h.node.metadata.get("file_name") == "alpha.pdf" for h in alpha_hits))
        beta_hits = retrieval.hybrid_retrieval("block-sparse routing transformer")
        self.assertTrue(any(h.node.metadata.get("file_name") == "beta.pdf" for h in beta_hits))

        # 5. Delete alpha.pdf and verify beta.pdf remains intact in both ChromaDB and BM25
        docs = self.client.get("/documents").json()["documents"]
        alpha_doc = next(d for d in docs if d["file_name"] == "alpha.pdf")
        del_resp = self.client.delete(f"/documents/{alpha_doc['doc_id']}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertTrue(del_resp.json()["index_ready"])
        self.assertFalse(Path(alpha_doc["stored_path"]).exists())

        remaining_hits = retrieval.hybrid_retrieval("quantum annealing Ising")
        self.assertFalse(any(h.node.metadata.get("file_name") == "alpha.pdf" for h in remaining_hits))
        beta_after = retrieval.hybrid_retrieval("block-sparse routing transformer")
        self.assertTrue(any(h.node.metadata.get("file_name") == "beta.pdf" for h in beta_after))

        # 6. Clear all documents
        clear_resp = self.client.delete("/documents")
        self.assertEqual(clear_resp.status_code, 200)
        self.assertFalse(clear_resp.json()["index_ready"])
        self.assertEqual(self.client.get("/documents").json()["documents"], [])
        self.assertEqual(retrieval.hybrid_retrieval("transformer"), [])


if __name__ == "__main__":
    unittest.main()
