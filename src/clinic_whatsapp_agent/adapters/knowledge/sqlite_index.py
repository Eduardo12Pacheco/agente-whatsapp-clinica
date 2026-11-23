"""SQLite knowledge index with FTS5 and sqlite-vec support (D8).

``knowledge-*.sqlite`` files use the standard library ``sqlite3`` module (not
SQLAlchemy). Every chunk keeps its float32 embedding so a pure-Python cosine
fallback produces the same ranking when the ``vec0`` extension cannot be
loaded. All blocking calls are performed by the retriever in a worker thread.
"""

from __future__ import annotations

import sqlite3
import threading
from array import array
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any

from clinic_whatsapp_agent.adapters.embeddings.vectors import l2_normalise
from clinic_whatsapp_agent.adapters.knowledge.chunking import ParsedDocument

__all__ = [
    "ChunkRecord",
    "SqliteKnowledgeIndex",
    "open_knowledge_db",
    "unpack_vector",
]

_EMBEDDING_FORMAT = "f"


def open_knowledge_db(path: Path) -> tuple[sqlite3.Connection, bool]:
    """Open one knowledge database and try to load the ``vec0`` extension."""
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=5000")
    vec_ok = False
    if hasattr(connection, "enable_load_extension"):
        try:
            import sqlite_vec  # type: ignore[import-untyped]  # noqa: PLC0415

            connection.enable_load_extension(True)
            sqlite_vec.load(connection)
            connection.enable_load_extension(False)
            vec_ok = True
        except (sqlite3.OperationalError, AttributeError, OSError, ImportError):
            vec_ok = False
    return connection, vec_ok


def _serialize(vector: list[float]) -> bytes:
    return array(_EMBEDDING_FORMAT, vector).tobytes()


def unpack_vector(blob: bytes) -> list[float]:
    """Return the float32 values stored in ``blob``."""
    values = array(_EMBEDDING_FORMAT)
    values.frombytes(blob)
    return list(values)


@dataclass(frozen=True, slots=True)
class ChunkRecord:
    """A chunk row joined with its document title."""

    id: int
    doc_id: str
    title: str
    heading: str
    text: str
    classification: str
    ordinal: int


class SqliteKnowledgeIndex:
    """Physical knowledge index (documents, chunks, FTS5 and optional vec0)."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._lock = threading.RLock()
        self._connection: sqlite3.Connection | None = None
        self._vec_ok = False
        self._dimension = 0

    @property
    def path(self) -> Path:
        """Database file path."""
        return self._path

    @property
    def vec_ok(self) -> bool:
        """Whether the ``vec0`` extension is active for this index."""
        return self._vec_ok

    def open(self) -> None:
        """Open the database (creating an empty schema on first use)."""
        with self._lock:
            if self._connection is not None:
                return
            self._connection, self._vec_ok = open_knowledge_db(self._path)
            meta = self.meta()
            if "dimension" in meta:
                self._dimension = int(meta["dimension"])
            if meta and self._vec_ok:
                self.ensure_schema(self._dimension, meta.get("embedder_id", ""))

    def close(self) -> None:
        """Close the connection if open."""
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    @property
    def connection(self) -> sqlite3.Connection:
        """Open connection, raising if :meth:`open` was not called."""
        with self._lock:
            if self._connection is None:
                self.open()
            assert self._connection is not None  # noqa: S101 - narrowed above
            return self._connection

    def _table_exists(self, name: str) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name = ?",
            (name,),
        ).fetchone()
        return row is not None

    def meta(self) -> dict[str, str]:
        """Read the ``meta`` key/value table (empty when absent)."""
        if not self._table_exists("meta"):
            return {}
        rows = self.connection.execute("SELECT key, value FROM meta").fetchall()
        return {str(row["key"]): str(row["value"]) for row in rows}

    def set_meta(self, values: dict[str, str]) -> None:
        """Upsert several ``meta`` values."""
        with self._lock, self.connection:
            for key, value in values.items():
                self.connection.execute(
                    "INSERT INTO meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )

    def ensure_schema(self, dimension: int, embedder_id: str) -> None:
        """Create the schema if missing; initialise ``meta`` on first use."""
        with self._lock, self.connection:
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS documents("
                "id TEXT PRIMARY KEY, title TEXT NOT NULL, version TEXT, "
                "classification TEXT NOT NULL, path TEXT, sha256 TEXT NOT NULL)"
            )
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS chunks("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL, "
                "ord INTEGER NOT NULL, heading TEXT, text TEXT NOT NULL, "
                "classification TEXT NOT NULL, embedding BLOB NOT NULL)"
            )
            self.connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id)"
            )
            if not self._table_exists("chunks_fts"):
                self.connection.execute(
                    "CREATE VIRTUAL TABLE chunks_fts USING fts5("
                    "text, heading, content='chunks', content_rowid='id', "
                    "tokenize='unicode61 remove_diacritics 2')"
                )
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT)"
            )
            if dimension > 0:
                self._dimension = dimension
                self._ensure_vec_table(dimension)
            existing = dict(self.connection.execute("SELECT key, value FROM meta").fetchall())
            if "embedder_id" not in existing and embedder_id:
                self.connection.execute(
                    "INSERT INTO meta(key, value) VALUES('embedder_id', ?)", (embedder_id,)
                )
            if "dimension" not in existing and dimension > 0:
                self.connection.execute(
                    "INSERT INTO meta(key, value) VALUES('dimension', ?)", (str(dimension),)
                )

    def _ensure_vec_table(self, dimension: int) -> None:
        if not self._vec_ok:
            return
        if not self._table_exists("chunks_vec"):
            self.connection.execute(
                f"CREATE VIRTUAL TABLE chunks_vec USING vec0(embedding float[{int(dimension)}])"
            )
            rows = self.connection.execute("SELECT id, embedding FROM chunks").fetchall()
            for row in rows:
                self.connection.execute(
                    "INSERT INTO chunks_vec(rowid, embedding) VALUES(?, ?)",
                    (row["id"], row["embedding"]),
                )

    def reset(self, *, embedder_id: str, dimension: int) -> None:
        """Drop every table and rebuild the schema for a new embedder."""
        with self._lock, self.connection:
            for table in ("chunks_vec", "chunks_fts", "chunks", "documents", "meta"):
                self.connection.execute(f"DROP TABLE IF EXISTS {table}")
            self._dimension = dimension
            self.ensure_schema(dimension, embedder_id)

    def document_count(self) -> int:
        """Number of indexed documents."""
        row = self.connection.execute("SELECT count(*) AS n FROM documents").fetchone()
        return int(row["n"])

    def chunk_count(self) -> int:
        """Number of indexed chunks."""
        row = self.connection.execute("SELECT count(*) AS n FROM chunks").fetchone()
        return int(row["n"])

    def document_ids(self) -> set[str]:
        """Ids of every indexed document."""
        rows = self.connection.execute("SELECT id FROM documents").fetchall()
        return {str(row["id"]) for row in rows}

    def document_sha256(self, doc_id: str) -> str | None:
        """Stored content digest of one document, if present."""
        row = self.connection.execute(
            "SELECT sha256 FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        return None if row is None else str(row["sha256"])

    def delete_document(self, doc_id: str) -> None:
        """Remove one document, its chunks and its search entries."""
        with self._lock, self.connection:
            rows = self.connection.execute(
                "SELECT id, text, heading FROM chunks WHERE doc_id = ?", (doc_id,)
            ).fetchall()
            if self._vec_ok and self._table_exists("chunks_vec"):
                for row in rows:
                    self.connection.execute("DELETE FROM chunks_vec WHERE rowid = ?", (row["id"],))
            for row in rows:
                self.connection.execute(
                    "INSERT INTO chunks_fts(chunks_fts, rowid, text, heading) "
                    "VALUES('delete', ?, ?, ?)",
                    (row["id"], row["text"], row["heading"] or ""),
                )
            self.connection.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
            self.connection.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    def upsert_document(self, document: ParsedDocument, vectors: list[list[float]]) -> None:
        """Insert or replace one document and its chunk vectors atomically."""
        if len(vectors) != len(document.chunks):
            raise ValueError(
                f"expected {len(document.chunks)} vectors for {document.id}, got {len(vectors)}"
            )
        with self._lock, self.connection:
            self.delete_document(document.id)
            self.connection.execute(
                "INSERT INTO documents(id, title, version, classification, path, sha256) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                (
                    document.id,
                    document.title,
                    document.version,
                    document.classification,
                    document.path,
                    document.sha256,
                ),
            )
            for chunk, vector in zip(document.chunks, vectors, strict=True):
                cursor = self.connection.execute(
                    "INSERT INTO chunks(doc_id, ord, heading, text, classification, embedding) "
                    "VALUES(?, ?, ?, ?, ?, ?)",
                    (
                        document.id,
                        chunk.ordinal,
                        chunk.heading,
                        chunk.text,
                        document.classification,
                        _serialize(l2_normalise(vector)),
                    ),
                )
                chunk_id = int(cursor.lastrowid or 0)
                self.connection.execute(
                    "INSERT INTO chunks_fts(rowid, text, heading) VALUES(?, ?, ?)",
                    (chunk_id, chunk.text, chunk.heading),
                )
                if self._vec_ok and self._table_exists("chunks_vec"):
                    import sqlite_vec  # noqa: PLC0415

                    self.connection.execute(
                        "INSERT INTO chunks_vec(rowid, embedding) VALUES(?, ?)",
                        (chunk_id, sqlite_vec.serialize_float32(l2_normalise(vector))),
                    )

    def fts(self, query: str, k: int) -> list[int]:
        """Return up to ``k`` chunk ids ordered by FTS5 ``bm25`` relevance."""
        from clinic_whatsapp_agent.domain.text import tokenize  # noqa: PLC0415

        minimum_token_chars = 2
        tokens = [token for token in tokenize(query) if len(token) >= minimum_token_chars]
        if not tokens:
            return []
        match = " OR ".join(f'"{token}"' for token in tokens)
        rows = self.connection.execute(
            "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? "
            "ORDER BY bm25(chunks_fts), rowid LIMIT ?",
            (match, int(k)),
        ).fetchall()
        return [int(row["rowid"]) for row in rows]

    def knn(self, vector: list[float], k: int) -> list[tuple[int, float]]:
        """Return ``(chunk_id, cosine_similarity)`` pairs sorted best first."""
        normalized = l2_normalise(vector)
        if self._vec_ok and self._table_exists("chunks_vec"):
            import sqlite_vec  # noqa: PLC0415

            limit = max(1, int(k))
            rows = self.connection.execute(
                "SELECT rowid, distance FROM chunks_vec "
                "WHERE embedding MATCH ? ORDER BY distance LIMIT ?",
                (sqlite_vec.serialize_float32(normalized), limit),
            ).fetchall()
            return [
                (int(row["rowid"]), max(0.0, 1.0 - (float(row["distance"]) ** 2) / 2.0))
                for row in rows
            ]
        rows = self.connection.execute("SELECT id, embedding FROM chunks").fetchall()
        scored = [
            (int(row["id"]), _dot(normalized, unpack_vector(row["embedding"]))) for row in rows
        ]
        scored.sort(key=lambda item: (-item[1], item[0]))
        return scored[: int(k)]

    def chunk(self, chunk_id: int) -> ChunkRecord | None:
        """Return one chunk joined with its document title."""
        row = self.connection.execute(
            "SELECT c.id, c.doc_id, d.title, c.heading, c.text, c.classification, c.ord "
            "FROM chunks c JOIN documents d ON d.id = c.doc_id WHERE c.id = ?",
            (chunk_id,),
        ).fetchone()
        if row is None:
            return None
        return ChunkRecord(
            id=int(row["id"]),
            doc_id=str(row["doc_id"]),
            title=str(row["title"]),
            heading=str(row["heading"] or ""),
            text=str(row["text"]),
            classification=str(row["classification"]),
            ordinal=int(row["ord"]),
        )

    def chunks(self, chunk_ids: list[int]) -> list[ChunkRecord]:
        """Return the given chunks in the requested order."""
        records: list[ChunkRecord] = []
        for chunk_id in chunk_ids:
            record = self.chunk(chunk_id)
            if record is not None:
                records.append(record)
        return records

    def stats(self) -> dict[str, Any]:
        """Structural information about this index (for ``doctor`` and the API)."""
        return {
            "path": str(self._path),
            "documents": self.document_count(),
            "chunks": self.chunk_count(),
            "embedder_id": self.meta().get("embedder_id"),
            "dimension": self.meta().get("dimension"),
            "mode": "hybrid" if self._vec_ok else "vector-fallback",
        }


def bundled_sample_dir() -> Any:
    """Return the packaged ``sample_data`` resource root."""
    return files("clinic_whatsapp_agent.sample_data")


def _dot(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))
