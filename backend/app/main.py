import csv
import io
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.llm import build_extractor
from app.pipeline import Pipeline, ReviewError
from app.schemas import InvoiceFields
from app.store import Store

EXPORT_COLUMNS = (
    "document_id",
    "vendor_name",
    "vendor_tax_id",
    "invoice_number",
    "issue_date",
    "due_date",
    "currency",
    "po_number",
    "subtotal",
    "tax",
    "total",
    "approved_by",
)


def create_app(settings: Settings | None = None, pipeline: Pipeline | None = None) -> FastAPI:
    settings = settings or get_settings()
    pipeline = pipeline or Pipeline(
        settings, Store(settings.database_path), build_extractor(settings)
    )
    store = pipeline.store

    app = FastAPI(title="Invoice Extraction Pipeline", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def auth(x_api_token: Annotated[str | None, Header()] = None) -> None:
        if settings.api_token and x_api_token != settings.api_token:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bad or missing X-API-Token")

    Auth = Annotated[None, Depends(auth)]
    Reviewer = Annotated[str, Header(alias="X-Reviewer")]

    def doc_or_404(doc_id: str) -> dict[str, Any]:
        doc = store.get(doc_id)
        if doc is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "document not found")
        return doc

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "extractor": pipeline.extractor.name,
            "auto_approve": settings.auto_approve,
            "dry_run": settings.dry_run,
        }

    @app.post("/documents", status_code=status.HTTP_201_CREATED)
    async def upload(_: Auth, files: Annotated[list[UploadFile], File()]) -> list[dict[str, Any]]:
        limit = settings.max_upload_mb * 1024 * 1024
        results = []
        for f in files:
            content = await f.read(limit + 1)
            if len(content) > limit:
                raise HTTPException(
                    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    f"{f.filename} is over {settings.max_upload_mb} MB",
                )
            doc, created = pipeline.ingest(f.filename or "upload", content)
            results.append({**_summary(doc), "duplicate_upload": not created})
        return results

    @app.get("/documents")
    def list_documents(
        _: Auth,
        status_filter: Annotated[str | None, Query(alias="status")] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return [_summary(d) for d in store.list_documents(status_filter, min(max(limit, 1), 500))]

    @app.get("/documents/{doc_id}")
    def get_document(doc_id: str, _: Auth) -> dict[str, Any]:
        doc = doc_or_404(doc_id)
        doc.pop("file_path", None)
        return doc

    @app.get("/documents/{doc_id}/file")
    def get_file(doc_id: str, _: Auth) -> FileResponse:
        doc = doc_or_404(doc_id)
        if not doc.get("file_path"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "original file not kept")
        media = "application/pdf" if doc["filename"].lower().endswith(".pdf") else "text/plain"
        return FileResponse(
            doc["file_path"],
            media_type=media,
            filename=doc["filename"],
            content_disposition_type="inline",
        )

    @app.put("/documents/{doc_id}/fields")
    def correct(
        doc_id: str, fields: InvoiceFields, _: Auth, reviewer: Reviewer = "reviewer"
    ) -> dict[str, Any]:
        doc_or_404(doc_id)
        try:
            return pipeline.correct(doc_id, fields, by=reviewer)
        except ReviewError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc

    class Approve(BaseModel):
        override_reason: str | None = Field(None, max_length=500)

    @app.post("/documents/{doc_id}/approve")
    def approve(
        doc_id: str, body: Approve, _: Auth, reviewer: Reviewer = "reviewer"
    ) -> dict[str, Any]:
        doc_or_404(doc_id)
        try:
            return pipeline.approve(doc_id, by=reviewer, override_reason=body.override_reason)
        except ReviewError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc

    class Reject(BaseModel):
        reason: str = Field(min_length=3, max_length=500)

    @app.post("/documents/{doc_id}/reject")
    def reject(
        doc_id: str, body: Reject, _: Auth, reviewer: Reviewer = "reviewer"
    ) -> dict[str, Any]:
        doc_or_404(doc_id)
        try:
            return pipeline.reject(doc_id, by=reviewer, reason=body.reason)
        except ReviewError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc

    @app.post("/demo/samples", status_code=status.HTTP_201_CREATED)
    def load_samples(_: Auth) -> list[dict[str, Any]]:
        """Run the bundled sample invoices through the pipeline (for demos and screenshots)."""
        folder = Path(settings.samples_dir) if settings.samples_dir else None
        if folder is None or not folder.is_dir():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no samples folder configured")
        results = []
        for path in sorted(folder.glob("*.pdf")):
            doc, created = pipeline.ingest(path.name, path.read_bytes())
            results.append({**_summary(doc), "duplicate_upload": not created})
        return results

    @app.get("/stats")
    def stats(_: Auth) -> dict[str, Any]:
        return store.stats()

    @app.get("/exports.csv")
    def exports_csv(_: Auth) -> Response:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=EXPORT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in store.list_exports():
            writer.writerow(row["payload"])
        return Response(
            buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="approved.csv"'},
        )

    app.state.pipeline = pipeline
    return app


def _summary(doc: dict[str, Any]) -> dict[str, Any]:
    fields = doc.get("fields") or {}
    issues = doc.get("issues") or []
    return {
        "id": doc["id"],
        "filename": doc["filename"],
        "status": doc["status"],
        "error": doc.get("error"),
        "vendor_name": fields.get("vendor_name"),
        "invoice_number": fields.get("invoice_number"),
        "total": fields.get("total"),
        "currency": fields.get("currency"),
        "errors": sum(1 for i in issues if i["severity"] == "error"),
        "warnings": sum(1 for i in issues if i["severity"] == "warning"),
        "corrected": len(doc.get("corrected_fields") or []),
        "decided_by": doc.get("decided_by"),
        "created_at": doc["created_at"],
    }


app = create_app()
