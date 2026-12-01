"""SQLite storage for documents, the review trail and exports. All SQL lives here."""

import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    file_path TEXT,
    pages INTEGER,
    status TEXT NOT NULL,
    error TEXT,
    text TEXT,
    model TEXT,
    extracted TEXT,
    fields TEXT,
    issues TEXT NOT NULL DEFAULT '[]',
    corrected_fields TEXT NOT NULL DEFAULT '[]',
    vendor_key TEXT,
    invoice_key TEXT,
    decided_by TEXT,
    decision_note TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    decided_at REAL
);
CREATE INDEX IF NOT EXISTS documents_status ON documents (status, created_at);
CREATE INDEX IF NOT EXISTS documents_invoice ON documents (vendor_key, invoice_key);

CREATE TABLE IF NOT EXISTS exports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents (id),
    target TEXT,
    payload TEXT NOT NULL,
    delivered INTEGER NOT NULL,
    created_at REAL NOT NULL
);
"""

_JSON = ("extracted", "fields", "issues", "corrected_fields", "payload")


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    for key in _JSON:
        if isinstance(out.get(key), str):
            out[key] = json.loads(out[key])
    return out


class Store:
    def __init__(self, path: str) -> None:
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
        finally:
            conn.close()

    def by_sha(self, sha256: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            return _row(
                conn.execute("SELECT * FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
            )

    def get(self, doc_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            return _row(conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone())

    def insert(self, **values: Any) -> dict[str, Any]:
        now = time.time()
        values = {
            "id": "doc_" + uuid.uuid4().hex[:12],
            "created_at": now,
            "updated_at": now,
            **values,
        }
        for key in _JSON:
            if key in values and not isinstance(values[key], str):
                values[key] = json.dumps(values[key])
        cols = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        with self.connect() as conn:
            conn.execute(f"INSERT INTO documents ({cols}) VALUES ({marks})", list(values.values()))
        return self.get(values["id"])  # type: ignore[return-value]

    def update(self, doc_id: str, **values: Any) -> dict[str, Any]:
        values["updated_at"] = time.time()
        for key in _JSON:
            if key in values and not isinstance(values[key], str):
                values[key] = json.dumps(values[key])
        sets = ", ".join(f"{k} = ?" for k in values)
        with self.connect() as conn:
            conn.execute(f"UPDATE documents SET {sets} WHERE id = ?", [*values.values(), doc_id])
        return self.get(doc_id)  # type: ignore[return-value]

    def find_duplicate(
        self, vendor_key: str, invoice_key: str, exclude_id: str | None
    ) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                """SELECT id FROM documents
                   WHERE vendor_key = ? AND invoice_key = ? AND id != ? AND status != 'rejected'
                   ORDER BY created_at LIMIT 1""",
                (vendor_key, invoice_key, exclude_id or ""),
            ).fetchone()
        return row["id"] if row else None

    def list_documents(self, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        sql = """SELECT id, filename, status, error, model, fields, issues, corrected_fields,
                        created_at, decided_at, decided_by FROM documents"""
        args: list[Any] = []
        if status:
            sql += " WHERE status = ?"
            args.append(status)
        sql += " ORDER BY created_at DESC LIMIT ?"
        args.append(limit)
        with self.connect() as conn:
            return [_row(r) for r in conn.execute(sql, args).fetchall()]  # type: ignore[misc]

    def stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            by_status = {
                r["status"]: r["n"]
                for r in conn.execute("SELECT status, COUNT(*) AS n FROM documents GROUP BY status")
            }
            auto = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE status = 'approved' AND decided_by = 'auto'"
            ).fetchone()[0]
            corrected = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE corrected_fields != '[]'"
            ).fetchone()[0]
        processed = sum(n for s, n in by_status.items() if s != "failed")
        return {
            "by_status": by_status,
            "processed": processed,
            "straight_through": auto,
            "straight_through_rate": round(auto / processed, 3) if processed else None,
            "corrected_by_people": corrected,
        }

    def add_export(
        self, document_id: str, target: str | None, payload: dict[str, Any], delivered: bool
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """INSERT INTO exports (document_id, target, payload, delivered, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (document_id, target, json.dumps(payload), int(delivered), time.time()),
            )

    def list_exports(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM exports ORDER BY id").fetchall()
        return [_row(r) for r in rows]  # type: ignore[misc]
