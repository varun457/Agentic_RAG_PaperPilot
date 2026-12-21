"""SQLite persistence for document library metadata and conversation history."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DB_PATH


@contextmanager
def get_connection(db_path: Path = DB_PATH):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                doc_id TEXT PRIMARY KEY,
                file_name TEXT NOT NULL,
                file_hash TEXT NOT NULL UNIQUE,
                stored_path TEXT NOT NULL,
                page_count INTEGER NOT NULL,
                chunk_count INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'indexed',
                uploaded_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                conversation_id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New conversation',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                message_id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources_json TEXT NOT NULL DEFAULT '[]',
                web_sources_json TEXT NOT NULL DEFAULT '[]',
                citation_audit_json TEXT NOT NULL DEFAULT '{}',
                route TEXT,
                llm_provider TEXT,
                created_at TEXT NOT NULL
            )
            """
        )


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- documents
def add_document(
    doc_id: str,
    file_name: str,
    file_hash: str,
    stored_path: str,
    page_count: int,
    chunk_count: int,
    status: str = "indexed",
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    init_db(db_path)
    uploaded_at = utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO documents (
                doc_id, file_name, file_hash, stored_path,
                page_count, chunk_count, status, uploaded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (doc_id, file_name, file_hash, stored_path, page_count, chunk_count, status, uploaded_at),
        )
    return {
        "doc_id": doc_id,
        "file_name": file_name,
        "file_hash": file_hash,
        "stored_path": stored_path,
        "page_count": page_count,
        "chunk_count": chunk_count,
        "status": status,
        "uploaded_at": uploaded_at,
    }


def get_document_by_hash(file_hash: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE file_hash = ?", (file_hash,)
        ).fetchone()
        return dict(row) if row else None


def get_document(doc_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE doc_id = ?", (doc_id,)
        ).fetchone()
        return dict(row) if row else None


def list_documents(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM documents ORDER BY uploaded_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def delete_document_record(doc_id: str, db_path: Path = DB_PATH) -> bool:
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
        return cur.rowcount > 0


def delete_all_document_records(db_path: Path = DB_PATH) -> int:
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM documents")
        return cur.rowcount


# ---------------------------------------------------------------- conversations
def create_conversation(
    title: str = "New conversation",
    conversation_id: str | None = None,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    init_db(db_path)
    cid = conversation_id or str(uuid.uuid4())
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO conversations (conversation_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (cid, title, now, now),
        )
    return {"conversation_id": cid, "title": title, "created_at": now, "updated_at": now}


def list_conversations(limit: int = 50, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT c.conversation_id, c.title, c.created_at, c.updated_at,
                   COUNT(m.message_id) AS message_count
            FROM conversations c
            LEFT JOIN messages m ON c.conversation_id = m.conversation_id
            GROUP BY c.conversation_id
            ORDER BY c.updated_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def _deserialize_message(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    return {
        "message_id": data["message_id"],
        "conversation_id": data["conversation_id"],
        "role": data["role"],
        "content": data["content"],
        "sources": json.loads(data.get("sources_json") or "[]"),
        "web_sources": json.loads(data.get("web_sources_json") or "[]"),
        "citation_audit": json.loads(data.get("citation_audit_json") or "{}"),
        "route": data.get("route"),
        "llm_provider": data.get("llm_provider"),
        "created_at": data["created_at"],
    }


def get_conversation(conversation_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        conv = conn.execute(
            "SELECT * FROM conversations WHERE conversation_id = ?", (conversation_id,)
        ).fetchone()
        if not conv:
            return None
        rows = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
            (conversation_id,),
        ).fetchall()
        result = dict(conv)
        result["messages"] = [_deserialize_message(r) for r in rows]
        return result


def delete_conversation(conversation_id: str, db_path: Path = DB_PATH) -> bool:
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM conversations WHERE conversation_id = ?", (conversation_id,)
        )
        return cur.rowcount > 0


def add_message(
    conversation_id: str,
    role: str,
    content: str,
    sources: list[dict[str, Any]] | None = None,
    web_sources: list[dict[str, Any]] | None = None,
    citation_audit: dict[str, Any] | None = None,
    route: str | None = None,
    llm_provider: str | None = None,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    init_db(db_path)
    mid = str(uuid.uuid4())
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        conv = conn.execute(
            "SELECT title FROM conversations WHERE conversation_id = ?", (conversation_id,)
        ).fetchone()
        if not conv:
            conn.execute(
                """
                INSERT INTO conversations (conversation_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (conversation_id, "New conversation", now, now),
            )
            current_title = "New conversation"
        else:
            current_title = conv["title"]

        conn.execute(
            """
            INSERT INTO messages (
                message_id, conversation_id, role, content,
                sources_json, web_sources_json, citation_audit_json,
                route, llm_provider, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mid,
                conversation_id,
                role,
                content,
                json.dumps(sources or []),
                json.dumps(web_sources or []),
                json.dumps(citation_audit or {}),
                route,
                llm_provider,
                now,
            ),
        )

        new_title = current_title
        if role == "user" and current_title == "New conversation":
            trimmed = " ".join(content.strip().split())
            new_title = (trimmed[:42] + "...") if len(trimmed) > 42 else (trimmed or "New conversation")

        conn.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE conversation_id = ?",
            (new_title, now, conversation_id),
        )

    return {
        "message_id": mid,
        "conversation_id": conversation_id,
        "role": role,
        "content": content,
        "sources": sources or [],
        "web_sources": web_sources or [],
        "citation_audit": citation_audit or {},
        "route": route,
        "llm_provider": llm_provider,
        "created_at": now,
    }


def get_recent_messages(
    conversation_id: str,
    limit: int = 8,
    db_path: Path = DB_PATH,
) -> list[dict[str, str]]:
    """Return the most recent messages in chronological order for context windowing."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT role, content FROM (
                SELECT role, content, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            ) sub
            ORDER BY created_at ASC
            """,
            (conversation_id, limit),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in rows]
