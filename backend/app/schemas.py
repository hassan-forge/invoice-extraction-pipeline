from typing import Literal

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    description: str
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None


class InvoiceFields(BaseModel):
    """What we pull out of an invoice. Every field may be missing; validation decides if it
    matters."""

    vendor_name: str | None = None
    vendor_tax_id: str | None = Field(None, description="VAT, GST or tax number as printed")
    invoice_number: str | None = None
    issue_date: str | None = Field(None, description="YYYY-MM-DD")
    due_date: str | None = Field(None, description="YYYY-MM-DD")
    currency: str | None = Field(None, description="ISO 4217 code such as USD or EUR")
    po_number: str | None = None
    bill_to: str | None = Field(None, description="Customer company name only")
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = Field(None, description="Total amount due as printed")


Severity = Literal["error", "warning"]


class Issue(BaseModel):
    field: str | None
    code: str
    severity: Severity
    message: str


Status = Literal["needs_review", "approved", "rejected", "failed"]
