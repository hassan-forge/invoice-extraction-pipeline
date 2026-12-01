import io

import pytest
from pypdf import PdfWriter

from app.pipeline import ReviewError
from app.schemas import InvoiceFields
from tests.conftest import sample


def ingest(pipeline, name):
    doc, _ = pipeline.ingest(*sample(name))
    return doc


def test_clean_invoice_is_approved_and_exported(pipeline):
    doc = ingest(pipeline, "01")
    assert doc["status"] == "approved"
    assert doc["decided_by"] == "auto"
    assert doc["fields"]["total"] == 1947.0
    (export,) = pipeline.store.list_exports()
    assert export["payload"]["invoice_number"] == "HCL-2026-0412"


def test_european_formats_are_read_correctly(pipeline):
    doc = ingest(pipeline, "02")
    assert doc["status"] == "approved"
    f = doc["fields"]
    assert (f["issue_date"], f["currency"], f["subtotal"], f["total"]) == (
        "2026-11-12",
        "EUR",
        2280.0,
        2713.2,
    )
    assert f["line_items"][0]["unit_price"] == 0.84


@pytest.mark.parametrize(
    "name,code",
    [
        ("03", "total_mismatch"),
        ("04", "missing"),
        ("05", "due_before_issue"),
    ],
)
def test_bad_invoices_go_to_a_person(pipeline, name, code):
    doc = ingest(pipeline, name)
    assert doc["status"] == "needs_review"
    assert code in {i["code"] for i in doc["issues"]}
    assert pipeline.store.list_exports() == []


def test_same_file_twice_is_one_document(pipeline):
    first, created = pipeline.ingest(*sample("01"))
    again, created_again = pipeline.ingest(*sample("01"))
    assert created and not created_again
    assert again["id"] == first["id"]


def test_same_invoice_in_a_different_file_is_flagged_as_duplicate(pipeline):
    ingest(pipeline, "01")
    name, content = sample("01")
    doc, _ = pipeline.ingest("resent-" + name, content + b"\n% resent by email\n")
    assert doc["status"] == "needs_review"
    assert [i["code"] for i in doc["issues"]] == ["duplicate"]


def test_reviewer_fixes_a_field_then_approves(pipeline):
    doc = ingest(pipeline, "04")
    fields = InvoiceFields(**{**doc["fields"], "invoice_number": "OOS-1187"})
    doc = pipeline.correct(doc["id"], fields, by="amina")
    # The number was typed by a person, so it is not on the page: a warning, not an error.
    assert [(i["code"], i["severity"]) for i in doc["issues"]] == [("not_in_document", "warning")]
    assert doc["corrected_fields"] == ["invoice_number"]
    assert doc["status"] == "needs_review"  # a corrected document is never auto-approved

    doc = pipeline.approve(doc["id"], by="amina")
    assert (doc["status"], doc["decided_by"]) == ("approved", "amina")
    assert doc["extracted"]["invoice_number"] is None  # the model's original output is kept


def test_approve_with_errors_needs_an_override_reason(pipeline):
    doc = ingest(pipeline, "03")
    with pytest.raises(ReviewError, match="override"):
        pipeline.approve(doc["id"], by="amina")
    doc = pipeline.approve(
        doc["id"], by="amina", override_reason="vendor confirmed a $100 handling fee by phone"
    )
    assert doc["status"] == "approved"
    assert doc["decision_note"].startswith("override:")


def test_reject_and_no_changes_after_a_decision(pipeline):
    doc = ingest(pipeline, "05")
    doc = pipeline.reject(doc["id"], by="amina", reason="wrong dates, asked vendor to reissue")
    assert doc["status"] == "rejected"
    with pytest.raises(ReviewError):
        pipeline.approve(doc["id"], by="amina")
    with pytest.raises(ReviewError):
        pipeline.correct(doc["id"], InvoiceFields(), by="amina")


def test_a_rejected_invoice_does_not_block_its_reissue(pipeline):
    doc = ingest(pipeline, "01")
    pipeline.store.update(doc["id"], status="rejected")
    name, content = sample("01")
    reissued, _ = pipeline.ingest(name, content + b"\n% v2\n")
    assert reissued["status"] == "approved"


def test_scanned_pdf_fails_with_a_clear_reason(pipeline):
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    doc, _ = pipeline.ingest("scan.pdf", buf.getvalue())
    assert doc["status"] == "failed"
    assert "scanned" in doc["error"]


def test_unsupported_file_type(pipeline):
    doc, _ = pipeline.ingest("invoice.docx", b"PK\x03\x04 not a pdf")
    assert doc["status"] == "failed"
    assert "not supported" in doc["error"]


def test_plain_text_invoices_work(pipeline):
    text = (
        b"Tiny Vendor\nInvoice No: T-1\nInvoice Date: 2026-11-01\nCurrency: USD\n"
        b"Subtotal: 10.00\nTax: 0.00\nTotal Due: 10.00\n"
    )
    doc, _ = pipeline.ingest("t.txt", text)
    assert doc["status"] == "approved"
