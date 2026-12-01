"""Checks that decide whether a person needs to look at an invoice.

The model is never asked how confident it is. Self-reported confidence is not calibrated, and a
model that misreads a total will happily say it is sure. Instead every extracted value is
checked against things that can be verified: is it printed in the document, do the numbers add
up, do the dates make sense, have we already been billed for this invoice.
"""

import re
from datetime import date

from app.normalize import amount_variants, collapse, date_variants, squash
from app.schemas import InvoiceFields, Issue

REQUIRED = ("vendor_name", "invoice_number", "issue_date", "currency", "total")


def _error(field: str | None, code: str, message: str) -> Issue:
    return Issue(field=field, code=code, severity="error", message=message)


def _warning(field: str | None, code: str, message: str) -> Issue:
    return Issue(field=field, code=code, severity="warning", message=message)


def is_grounded(field: str, value: object, text: str) -> bool:
    """Is this value actually printed in the source document?"""
    if value is None:
        return True
    if field in ("subtotal", "tax", "total") and isinstance(value, int | float):
        # Whole numbers only: 0.00 must not count as found inside 1,850.00.
        return any(
            re.search(rf"(?<![\d.,]){re.escape(v)}(?![\d]|[.,]\d)", text)
            for v in amount_variants(float(value))
        )
    if field in ("issue_date", "due_date"):
        return any(v.lower() in text.lower() for v in date_variants(str(value)))
    if field in ("vendor_tax_id", "invoice_number", "po_number"):
        return squash(str(value)) in squash(text)
    if field == "currency":
        return True  # often implied by a symbol, checked against the allow-list instead
    return collapse(str(value)) in collapse(text)


def validate(
    fields: InvoiceFields,
    text: str,
    *,
    today: date,
    tolerance: float,
    allowed_currencies: list[str],
    duplicate_of: str | None = None,
) -> list[Issue]:
    issues: list[Issue] = []
    f = fields

    for name in REQUIRED:
        if getattr(f, name) in (None, ""):
            issues.append(_error(name, "missing", f"{name.replace('_', ' ')} not found"))

    # Every value must be traceable to the page. This is what catches a hallucinated number.
    for name in (
        "vendor_name",
        "invoice_number",
        "vendor_tax_id",
        "po_number",
        "issue_date",
        "due_date",
        "subtotal",
        "tax",
        "total",
    ):
        value = getattr(f, name)
        if value not in (None, "") and not is_grounded(name, value, text):
            issues.append(
                _warning(
                    name,
                    "not_in_document",
                    f"{name.replace('_', ' ')} '{value}' is not printed in the document",
                )
            )

    if f.currency and f.currency not in allowed_currencies:
        issues.append(
            _error("currency", "currency_not_allowed", f"{f.currency} is not an accepted currency")
        )

    if f.total is not None and f.total <= 0:
        issues.append(_error("total", "non_positive_total", "total must be above zero"))

    # Arithmetic. Vendors do make mistakes, and so do models reading a smudged scan.
    line_sum = round(sum(li.amount or 0 for li in f.line_items), 2)
    if f.line_items and f.subtotal is not None and abs(line_sum - f.subtotal) > tolerance:
        issues.append(
            _error(
                "subtotal",
                "lines_do_not_add_up",
                f"line items add up to {line_sum:,.2f}, subtotal says {f.subtotal:,.2f}",
            )
        )
    if f.subtotal is not None and f.total is not None:
        expected = round(f.subtotal + (f.tax or 0), 2)
        if abs(expected - f.total) > tolerance:
            issues.append(
                _error(
                    "total",
                    "total_mismatch",
                    f"subtotal + tax = {expected:,.2f}, total says {f.total:,.2f} "
                    f"(difference {f.total - expected:+,.2f})",
                )
            )
    for i, li in enumerate(f.line_items, start=1):
        if li.quantity is None or li.unit_price is None or li.amount is None:
            continue
        if abs(li.quantity * li.unit_price - li.amount) > tolerance:
            issues.append(
                _warning(
                    "line_items",
                    "line_math",
                    f"line {i}: {li.quantity} x {li.unit_price} is not {li.amount}",
                )
            )

    issue_d = _as_date(f.issue_date)
    due_d = _as_date(f.due_date)
    if f.issue_date and issue_d is None:
        issues.append(_error("issue_date", "bad_date", f"cannot read date '{f.issue_date}'"))
    if f.due_date and due_d is None:
        issues.append(_error("due_date", "bad_date", f"cannot read date '{f.due_date}'"))
    if issue_d and due_d and due_d < issue_d:
        issues.append(
            _error(
                "due_date",
                "due_before_issue",
                f"due date {due_d} is before the issue date {issue_d}",
            )
        )
    if issue_d and issue_d > today:
        issues.append(_warning("issue_date", "future_date", f"issued in the future ({issue_d})"))

    if duplicate_of:
        issues.append(
            _error(
                "invoice_number",
                "duplicate",
                f"same vendor and invoice number as document {duplicate_of}",
            )
        )
    return issues


def _as_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def has_errors(issues: list[Issue]) -> bool:
    return any(i.severity == "error" for i in issues)
