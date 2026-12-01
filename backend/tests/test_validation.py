from datetime import date

from app.schemas import InvoiceFields, LineItem
from app.validation import is_grounded, validate

TEXT = """Harbourline Cloud Ltd
Invoice No: HCL-2026-0412
Invoice Date: 2026-11-03
Due Date: 2026-12-03
Support hours 6 95.00 570.00
Hosting 1 1,200.00 1,200.00
Subtotal: 1,770.00
Tax (10%): 177.00
Total Due: 1,947.00
"""

GOOD = InvoiceFields(
    vendor_name="Harbourline Cloud Ltd",
    invoice_number="HCL-2026-0412",
    issue_date="2026-11-03",
    due_date="2026-12-03",
    currency="USD",
    line_items=[
        LineItem(description="Support hours", quantity=6, unit_price=95, amount=570),
        LineItem(description="Hosting", quantity=1, unit_price=1200, amount=1200),
    ],
    subtotal=1770.0,
    tax=177.0,
    total=1947.0,
)


def check(fields: InvoiceFields, text: str = TEXT, **kw):
    kw.setdefault("today", date(2026, 12, 1))
    return validate(fields, text, tolerance=0.02, allowed_currencies=["USD", "EUR"], **kw)


def codes(issues):
    return sorted(i.code for i in issues)


def test_a_clean_invoice_has_no_issues():
    assert check(GOOD) == []


def test_missing_required_fields_are_errors():
    issues = check(GOOD.model_copy(update={"invoice_number": None, "total": None}))
    assert {(i.field, i.code, i.severity) for i in issues} >= {
        ("invoice_number", "missing", "error"),
        ("total", "missing", "error"),
    }


def test_total_that_does_not_add_up():
    bad = GOOD.model_copy(update={"total": 2047.0})
    (issue,) = [i for i in check(bad, TEXT.replace("1,947.00", "2,047.00"))]
    assert issue.code == "total_mismatch"
    assert "+100.00" in issue.message


def test_rounding_inside_the_tolerance_is_fine():
    assert check(GOOD.model_copy(update={"tax": 177.01}), TEXT + "177.01") == []


def test_line_items_must_add_up_to_the_subtotal():
    bad = GOOD.model_copy(update={"line_items": GOOD.line_items[:1]})
    assert "lines_do_not_add_up" in codes(check(bad))


def test_a_value_not_printed_in_the_document_is_flagged():
    # The classic hallucination: a plausible invoice number that is nowhere on the page.
    issues = check(GOOD.model_copy(update={"invoice_number": "HCL-2026-0413"}))
    assert [(i.field, i.code) for i in issues] == [("invoice_number", "not_in_document")]


def test_due_before_issue():
    bad = GOOD.model_copy(update={"due_date": "2026-10-03"})
    assert "due_before_issue" in codes(check(bad, TEXT + "2026-10-03"))


def test_future_issue_date_is_a_warning():
    issues = check(GOOD, today=date(2026, 11, 1))
    assert [(i.code, i.severity) for i in issues] == [("future_date", "warning")]


def test_currency_allow_list():
    assert "currency_not_allowed" in codes(check(GOOD.model_copy(update={"currency": "XYZ"})))


def test_duplicate_is_an_error():
    issues = check(GOOD, duplicate_of="doc_123")
    assert [(i.code, i.severity) for i in issues] == [("duplicate", "error")]


def test_line_math_is_a_warning():
    items = [GOOD.line_items[0].model_copy(update={"quantity": 5}), GOOD.line_items[1]]
    issues = check(GOOD.model_copy(update={"line_items": items}))
    assert [(i.code, i.severity) for i in issues] == [("line_math", "warning")]


def test_grounding_handles_formats_and_spacing():
    text = "VAT No: GB 304 5521 87\nTotal: 2.713,20\nDate: 12.11.2026"
    assert is_grounded("vendor_tax_id", "GB304552187", text)
    assert is_grounded("total", 2713.2, text)
    assert is_grounded("issue_date", "2026-11-12", text)
    assert not is_grounded("total", 2713.0, text)


def test_an_amount_inside_a_bigger_number_does_not_count():
    assert not is_grounded("tax", 0.0, "Freight 1,850.00\nTotal 1,850.00")
    assert is_grounded("tax", 0.0, "Tax (0%): 0.00")
