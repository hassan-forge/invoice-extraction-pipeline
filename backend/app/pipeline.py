"""Upload -> text -> extract -> check -> approve automatically or send to a person.

    ingest()          a new file
    correct()         a reviewer edits fields; checks run again
    approve()         by a person, or automatically when there are no issues
    reject()          with a reason

Every decision is recorded with who made it, and the model's original output is kept next to
the reviewer's version so corrections can become new eval cases.
"""

import hashlib
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path, PurePath
from typing import Any

import httpx

from app.config import Settings
from app.llm.base import Extractor
from app.normalize import collapse, squash
from app.schemas import InvoiceFields
from app.store import Store
from app.text import NoTextLayer, UnsupportedDocument, extract_text
from app.validation import validate


class ReviewError(Exception):
    """The requested change is not allowed in the document's current state."""


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        extractor: Extractor,
        today: Callable[[], date] = date.today,
        http: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.extractor = extractor
        self.today = today
        self.http = http or httpx.Client(timeout=15)

    # ---- ingest -----------------------------------------------------------------------------

    def ingest(self, filename: str, content: bytes) -> tuple[dict[str, Any], bool]:
        """Returns (document, created). The same file uploaded twice returns the first one."""
        sha = hashlib.sha256(content).hexdigest()
        existing = self.store.by_sha(sha)
        if existing:
            return existing, False

        safe_name = PurePath(filename).name[:200] or "upload"
        file_path = self._save(sha, safe_name, content)
        base = {"filename": safe_name, "sha256": sha, "file_path": str(file_path)}

        try:
            text, pages = extract_text(safe_name, content, self.settings.max_pages)
        except (UnsupportedDocument, NoTextLayer) as exc:
            return self.store.insert(**base, status="failed", error=str(exc)), True

        fields = self.extractor.extract(text)
        doc = self.store.insert(
            **base,
            pages=pages,
            text=text,
            model=self.extractor.name,
            extracted=fields.model_dump(),
            status="needs_review",
        )
        return self._check_and_route(doc, fields), True

    def _save(self, sha: str, name: str, content: bytes) -> Path:
        folder = Path(self.settings.upload_dir)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{sha[:16]}{PurePath(name).suffix.lower()}"
        path.write_bytes(content)
        return path

    def _check_and_route(self, doc: dict[str, Any], fields: InvoiceFields) -> dict[str, Any]:
        vendor_key = collapse(fields.vendor_name or "") or None
        invoice_key = squash(fields.invoice_number or "") or None
        duplicate_of = (
            self.store.find_duplicate(vendor_key, invoice_key, doc["id"])
            if vendor_key and invoice_key
            else None
        )
        issues = validate(
            fields,
            doc["text"],
            today=self.today(),
            tolerance=self.settings.amount_tolerance,
            allowed_currencies=self.settings.allowed_currencies,
            duplicate_of=duplicate_of,
        )
        doc = self.store.update(
            doc["id"],
            fields=fields.model_dump(),
            issues=[i.model_dump() for i in issues],
            vendor_key=vendor_key,
            invoice_key=invoice_key,
        )
        if not issues and self.settings.auto_approve and not doc["corrected_fields"]:
            return self._approve(doc, by="auto", note="no issues found")
        return doc

    # ---- review -----------------------------------------------------------------------------

    def correct(self, doc_id: str, fields: InvoiceFields, by: str) -> dict[str, Any]:
        doc = self._get(doc_id)
        if doc["status"] != "needs_review":
            raise ReviewError(f"document is {doc['status']}; only documents in review can change")
        before = doc["fields"] or {}
        after = fields.model_dump()
        changed = sorted(k for k in after if before.get(k) != after.get(k))
        corrected = sorted(set(doc["corrected_fields"]) | set(changed))
        doc = self.store.update(doc_id, corrected_fields=corrected, decided_by=by)
        return self._check_and_route(doc, fields)

    def approve(self, doc_id: str, by: str, override_reason: str | None = None) -> dict[str, Any]:
        doc = self._get(doc_id)
        if doc["status"] != "needs_review":
            raise ReviewError(f"document is already {doc['status']}")
        issues = doc["issues"]
        if has_errors_raw(issues) and not override_reason:
            raise ReviewError("fix the errors first, or approve with an override reason")
        note = f"override: {override_reason}" if override_reason else None
        return self._approve(doc, by=by, note=note)

    def reject(self, doc_id: str, by: str, reason: str) -> dict[str, Any]:
        doc = self._get(doc_id)
        if doc["status"] not in ("needs_review", "failed"):
            raise ReviewError(f"document is already {doc['status']}")
        return self.store.update(
            doc_id, status="rejected", decided_by=by, decision_note=reason, decided_at=self._now()
        )

    def _approve(self, doc: dict[str, Any], by: str, note: str | None) -> dict[str, Any]:
        doc = self.store.update(
            doc["id"], status="approved", decided_by=by, decision_note=note, decided_at=self._now()
        )
        self._export(doc)
        return doc

    def _export(self, doc: dict[str, Any]) -> None:
        payload = {
            "document_id": doc["id"],
            "source_file": doc["filename"],
            **doc["fields"],
            "approved_by": doc["decided_by"],
        }
        url = self.settings.export_webhook_url
        delivered = False
        if url and not self.settings.dry_run:
            # A failed delivery must not undo the approval. It stays in the exports table with
            # delivered = 0 so it can be resent.
            try:
                self.http.post(url, json=payload).raise_for_status()
                delivered = True
            except httpx.HTTPError:
                delivered = False
        self.store.add_export(doc["id"], url, payload, delivered)

    def _get(self, doc_id: str) -> dict[str, Any]:
        doc = self.store.get(doc_id)
        if doc is None:
            raise KeyError(doc_id)
        return doc

    @staticmethod
    def _now() -> float:
        return time.time()


def has_errors_raw(issues: list[dict[str, Any]]) -> bool:
    return any(i["severity"] == "error" for i in issues)
