"""Offline extractor for invoices laid out like the ones in samples/.

It exists so the pipeline, the review screen and the tests run without an API key. It reads
labelled fields ("Invoice No:", "Total Due:") and table rows that end in qty, unit price and
amount. A real supplier mix needs the model.
"""

import re

from app.normalize import currency_from_text, parse_amount, parse_date
from app.schemas import InvoiceFields, LineItem

_NUM = r"-?[\d.,]+"
_ROW = re.compile(
    rf"^(?P<desc>.+?)\s+(?P<qty>\d+(?:[.,]\d+)?)\s+(?P<unit>{_NUM})\s+"
    rf"(?P<amount>{_NUM})$"
)


def _label(text: str, *labels: str) -> str | None:
    for label in labels:
        m = re.search(rf"^\s*{label}\s*[:#]\s*(.+?)\s*$", text, re.IGNORECASE | re.MULTILINE)
        if m:
            return m[1]
    return None


class RegexExtractor:
    name = "regex (offline)"

    def __init__(self, slash_order: str = "DMY") -> None:
        self.slash_order = slash_order

    def extract(self, text: str) -> InvoiceFields:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

        bill_to = None
        for i, ln in enumerate(lines):
            if re.fullmatch(r"bill to:?", ln, re.IGNORECASE) and i + 1 < len(lines):
                bill_to = lines[i + 1]
                break

        items: list[LineItem] = []
        in_table = False
        for ln in lines:
            if re.match(r"description\b", ln, re.IGNORECASE):
                in_table = True
                continue
            if in_table and re.match(r"(subtotal|total)\b", ln, re.IGNORECASE):
                break
            if in_table and (m := _ROW.match(ln)):
                items.append(
                    LineItem(
                        description=m["desc"],
                        quantity=parse_amount(m["qty"]),
                        unit_price=parse_amount(m["unit"]),
                        amount=parse_amount(m["amount"]),
                    )
                )

        return InvoiceFields(
            vendor_name=lines[0] if lines else None,
            vendor_tax_id=_label(
                text,
                r"VAT(?: No| ID| Reg(?:istration)?(?: No)?)?",
                r"Tax ID",
                r"GST(?: No)?",
                r"NTN",
            ),
            invoice_number=_label(text, r"Invoice (?:No\.?|Number|#)"),
            issue_date=parse_date(
                _label(text, r"Invoice Date", r"Date of Issue", r"Date"), self.slash_order
            ),
            due_date=parse_date(_label(text, r"Due Date", r"Payment Due"), self.slash_order),
            currency=currency_from_text(text),
            po_number=_label(text, r"PO(?: Number| No\.?)?", r"Purchase Order"),
            bill_to=bill_to,
            line_items=items,
            subtotal=parse_amount(_label(text, r"Subtotal", r"Net Amount")),
            tax=parse_amount(_label(text, r"(?:Tax|VAT|GST)(?: \([^)]*\))?")),
            total=parse_amount(_label(text, r"Total Due", r"Amount Due", r"Total")),
        )
