"""
memory/embeddings.py
--------------------
Local vector memory using LanceDB — an embedded database that stores
Lance-format files on disk.  No server process required; no data leaves
your machine.

Embeddings are generated via LiteLLM (same provider already configured in
.env), so no additional API keys are needed.
"""
from __future__ import annotations

import os
import uuid
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

_TABLE_REPORTS = "analysis_reports"
_TABLE_FEEDBACK = "trade_feedback"

# LanceDB embedding dimension for gemini/text-embedding-004 is 768.
# Other models: text-embedding-3-small=1536, text-embedding-ada-002=1536.
_EMBED_DIM = 768


# ─── Embedding helper ────────────────────────────────────────────────────────

async def _embed(text: str) -> list[float]:
    """Generate a single embedding vector using LiteLLM."""
    import litellm
    from config.settings import settings

    try:
        response = await litellm.aembedding(
            model=settings.embedding_model,
            input=[text],
            api_key=(
                settings.gemini_api_key
                or settings.anthropic_api_key
                or settings.github_token
                or None
            ),
        )
        return response.data[0]["embedding"]
    except Exception as exc:
        logger.warning("memory.embed_error", error=str(exc))
        # Return zero vector as fallback so storage never hard-fails
        return [0.0] * _EMBED_DIM


# ─── DB client ───────────────────────────────────────────────────────────────

def _get_db():
    """Return a LanceDB connection (creates the directory if needed)."""
    import lancedb
    from config.settings import settings

    os.makedirs(settings.lancedb_path, exist_ok=True)
    return lancedb.connect(settings.lancedb_path)


def _ensure_reports_table(db):
    """Create the reports table if it doesn't exist yet."""
    import pyarrow as pa

    if _TABLE_REPORTS not in db.table_names():
        schema = pa.schema([
            pa.field("id", pa.string()),
            pa.field("symbol", pa.string()),
            pa.field("signal", pa.string()),
            pa.field("conviction", pa.string()),
            pa.field("evaluated_at", pa.string()),
            pa.field("document", pa.string()),
            pa.field("vector", pa.list_(pa.float32(), _EMBED_DIM)),
        ])
        db.create_table(_TABLE_REPORTS, schema=schema)
    return db.open_table(_TABLE_REPORTS)


def _ensure_feedback_table(db):
    """Create the feedback table if it doesn't exist yet."""
    import pyarrow as pa

    if _TABLE_FEEDBACK not in db.table_names():
        schema = pa.schema([
            pa.field("id", pa.string()),
            pa.field("symbol", pa.string()),
            pa.field("report_id", pa.string()),
            pa.field("feedback", pa.string()),
            pa.field("document", pa.string()),
            pa.field("vector", pa.list_(pa.float32(), _EMBED_DIM)),
        ])
        db.create_table(_TABLE_FEEDBACK, schema=schema)
    return db.open_table(_TABLE_FEEDBACK)


# ─── Public API ──────────────────────────────────────────────────────────────

async def store_report(symbol: str, report: dict[str, Any]) -> str:
    """
    Store an analysis report in LanceDB for future RAG retrieval.
    Returns the document ID.
    """
    try:
        document = (
            f"Symbol: {symbol}\n"
            f"Signal: {report.get('final_signal', 'NEUTRAL')}\n"
            f"Conviction: {report.get('conviction', 'LOW')}\n"
            f"Technical: {report.get('technical_summary', '')}\n"
            f"Fundamental: {report.get('fundamental_summary', '')}\n"
            f"Report: {report.get('report_markdown', '')[:1000]}"
        )

        doc_id = f"{symbol}_{report.get('evaluated_at', uuid.uuid4())}"
        vector = await _embed(document)

        db = _get_db()
        table = _ensure_reports_table(db)

        # Remove any existing entry for this doc_id before upserting
        try:
            table.delete(f"id = '{doc_id}'")
        except Exception:
            pass

        table.add([{
            "id": doc_id,
            "symbol": symbol,
            "signal": report.get("final_signal", "NEUTRAL"),
            "conviction": report.get("conviction", "LOW"),
            "evaluated_at": str(report.get("evaluated_at", "")),
            "document": document,
            "vector": vector,
        }])

        logger.info("memory.report_stored", symbol=symbol, doc_id=doc_id)
        return doc_id
    except Exception as exc:
        logger.warning("memory.store_error", symbol=symbol, error=str(exc))
        return ""


async def retrieve_similar_reports(symbol: str, query: str, n_results: int = 5) -> list[dict]:
    """
    Retrieve past analysis reports similar to the given query via vector search.
    Used to inject RAG context when generating new reports.
    """
    try:
        query_vector = await _embed(query)

        db = _get_db()
        if _TABLE_REPORTS not in db.table_names():
            return []

        table = db.open_table(_TABLE_REPORTS)

        search = table.search(query_vector).limit(n_results)
        if symbol:
            search = search.where(f"symbol = '{symbol}'", prefilter=True)

        rows = search.to_list()
        return [
            {
                "document": r["document"],
                "metadata": {
                    "symbol": r["symbol"],
                    "signal": r["signal"],
                    "conviction": r["conviction"],
                    "evaluated_at": r["evaluated_at"],
                },
            }
            for r in rows
        ]
    except Exception as exc:
        logger.warning("memory.retrieve_error", symbol=symbol, error=str(exc))
        return []


async def store_feedback(symbol: str, report_id: str, feedback: str, notes: str = "") -> None:
    """Store human trade feedback for the learning loop."""
    try:
        document = f"Symbol: {symbol} | Feedback: {feedback} | Notes: {notes}"
        vector = await _embed(document)

        db = _get_db()
        table = _ensure_feedback_table(db)

        table.add([{
            "id": str(uuid.uuid4()),
            "symbol": symbol,
            "report_id": report_id,
            "feedback": feedback,
            "document": document,
            "vector": vector,
        }])
    except Exception as exc:
        logger.warning("memory.feedback_error", symbol=symbol, error=str(exc))


def list_tables() -> list[str]:
    """Return names of all tables in the local LanceDB store."""
    try:
        return _get_db().table_names()
    except Exception:
        return []



async def store_report(symbol: str, report: dict[str, Any]) -> str:
    """
    Store an analysis report in ChromaDB for future RAG retrieval.
    Returns the document ID.
    """
    try:
        client = get_chroma_client()
        collection = client.get_or_create_collection(
            name=_COLLECTION_REPORTS,
            metadata={"hnsw:space": "cosine"},
        )

        doc_id = f"{symbol}_{report.get('evaluated_at', 'unknown')}"
        document = (
            f"Symbol: {symbol}\n"
            f"Signal: {report.get('final_signal', 'NEUTRAL')}\n"
            f"Conviction: {report.get('conviction', 'LOW')}\n"
            f"Technical: {report.get('technical_summary', '')}\n"
            f"Fundamental: {report.get('fundamental_summary', '')}\n"
            f"Report: {report.get('report_markdown', '')[:1000]}"
        )

        collection.upsert(
            ids=[doc_id],
            documents=[document],
            metadatas=[{
                "symbol": symbol,
                "signal": report.get("final_signal", "NEUTRAL"),
                "conviction": report.get("conviction", "LOW"),
                "evaluated_at": str(report.get("evaluated_at", "")),
            }],
        )
        logger.info("memory.report_stored", symbol=symbol, doc_id=doc_id)
        return doc_id
    except Exception as exc:
        logger.warning("memory.store_error", symbol=symbol, error=str(exc))
        return ""
