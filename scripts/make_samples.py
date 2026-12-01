"""Generate the sample invoices in samples/ (and the matching eval expectations).

    pip install reportlab
    python scripts/make_samples.py

All vendors and customers are made up. Each sample exists to exercise one path through the
pipeline: a clean invoice, European number and date formats, a total that does not add up, a
missing invoice number, and a due date before the issue date.
"""

import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
EXPECTED = ROOT / "backend" / "evals" / "expected"


def money(value: float, style: str) -> str:
    s = f"{value:,.2f}"
    if style == "eu":
        s = s.replace(",", "_").replace(".", ",").replace("_", ".")
    return s


def draw(path: Path, inv: dict) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    y = height - 60
    style = inv.get("number_style", "us")

    def line(
        text: str, size: int = 10, bold: bool = False, x: int = 50, gap: int = 15
    ) -> None:
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(x, y, text)
        y -= gap

    line(inv["vendor_name"], 16, bold=True, gap=18)
    for addr in inv["vendor_address"]:
        line(addr, 9, gap=12)
    if inv.get("vendor_tax_id"):
        line(f"{inv['tax_label']}: {inv['vendor_tax_id']}", 9, gap=12)
    y -= 18
    line("INVOICE", 20, bold=True, gap=26)

    if inv.get("invoice_number"):
        line(f"Invoice No: {inv['invoice_number']}")
    line(f"Invoice Date: {inv['issue_date_text']}")
    line(f"Due Date: {inv['due_date_text']}")
    if inv.get("po_number"):
        line(f"PO Number: {inv['po_number']}")
    line(f"Currency: {inv['currency']}")
    y -= 10
    line("Bill To:", bold=True)
    for b in inv["bill_to_lines"]:
        line(b, 10, gap=13)
    y -= 14

    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Description")
    c.drawRightString(360, y, "Qty")
    c.drawRightString(450, y, "Unit Price")
    c.drawRightString(540, y, "Amount")
    y -= 6
    c.line(50, y, 545, y)
    y -= 14
    c.setFont("Helvetica", 10)
    for item in inv["line_items"]:
        c.drawString(50, y, item["description"])
        qty = item["quantity"]
        c.drawRightString(360, y, str(int(qty)) if qty == int(qty) else str(qty))
        c.drawRightString(450, y, money(item["unit_price"], style))
        c.drawRightString(540, y, money(item["amount"], style))
        y -= 15
    y -= 4
    c.line(300, y, 545, y)
    y -= 16
    for label, value in (
        ("Subtotal", inv["subtotal"]),
        (inv["tax_line"], inv["tax"]),
        ("Total Due", inv["printed_total"]),
    ):
        c.setFont("Helvetica-Bold" if label == "Total Due" else "Helvetica", 10)
        c.drawString(330, y, f"{label}:")
        c.drawRightString(540, y, money(value, style))
        y -= 15
    y -= 24
    c.setFont("Helvetica", 8)
    c.drawString(50, y, inv.get("footer", "Thank you for your business."))
    c.save()


def item(description: str, quantity: float, unit_price: float) -> dict:
    return {
        "description": description,
        "quantity": quantity,
        "unit_price": unit_price,
        "amount": round(quantity * unit_price, 2),
    }


INVOICES = [
    {
        "name": "01-harbourline-clean",
        "expected_status": "approved",
        "vendor_name": "Harbourline Cloud Ltd",
        "vendor_address": ["14 Quay Road", "Leeds LS1 4AB, United Kingdom"],
        "tax_label": "VAT No",
        "vendor_tax_id": "GB 304 5521 87",
        "invoice_number": "HCL-2026-0412",
        "issue_date": "2026-11-03",
        "issue_date_text": "2026-11-03",
        "due_date": "2026-12-03",
        "due_date_text": "2026-12-03",
        "po_number": "PO-88213",
        "currency": "USD",
        "bill_to_lines": ["Acme Retail Inc.", "200 Market St, Austin TX"],
        "line_items": [
            item("Managed Kubernetes cluster (Nov)", 1, 1200.00),
            item("Support hours", 6, 95.00),
        ],
        "tax_line": "Tax (10%)",
        "tax_rate": 0.10,
    },
    {
        "name": "02-kestrel-eu-format",
        "expected_status": "approved",
        "vendor_name": "Kestrel Print GmbH",
        "vendor_address": ["Hafenstrasse 9", "20457 Hamburg, Germany"],
        "tax_label": "VAT ID",
        "vendor_tax_id": "DE 812 334 019",
        "invoice_number": "KP-55871",
        "issue_date": "2026-11-12",
        "issue_date_text": "12.11.2026",
        "due_date": "2026-12-12",
        "due_date_text": "12.12.2026",
        "currency": "EUR",
        "number_style": "eu",
        "bill_to_lines": ["Acme Retail GmbH", "Berlin, Germany"],
        "line_items": [
            item("Product catalogue print run", 2500, 0.84),
            item("Design proof and setup", 1, 180.00),
        ],
        "tax_line": "VAT (19%)",
        "tax_rate": 0.19,
    },
    {
        "name": "03-bluefin-total-mismatch",
        "expected_status": "needs_review",
        "vendor_name": "Bluefin Logistics LLC",
        "vendor_address": ["88 Pier Ave", "Long Beach CA 90802"],
        "tax_label": "Tax ID",
        "vendor_tax_id": "84-2219034",
        "invoice_number": "BL-7731",
        "issue_date": "2026-11-20",
        "issue_date_text": "Nov 20, 2026",
        "due_date": "2026-12-20",
        "due_date_text": "Dec 20, 2026",
        "currency": "USD",
        "bill_to_lines": ["Acme Retail Inc.", "200 Market St, Austin TX"],
        "line_items": [
            item("Container freight LA to Austin", 2, 1850.00),
            item("Fuel surcharge", 1, 240.00),
        ],
        "tax_line": "Tax (0%)",
        "tax_rate": 0.0,
        # The vendor's printed total is 100 more than the lines add up to.
        "printed_total_delta": 100.0,
    },
    {
        "name": "04-oakridge-missing-number",
        "expected_status": "needs_review",
        "vendor_name": "Oakridge Office Supply",
        "vendor_address": ["5 Elm Court", "Manchester M2 3HQ"],
        "tax_label": "VAT No",
        "vendor_tax_id": "GB 771 0042 15",
        "invoice_number": None,
        "issue_date": "2026-11-25",
        "issue_date_text": "25 Nov 2026",
        "due_date": "2026-12-25",
        "due_date_text": "25 Dec 2026",
        "currency": "GBP",
        "bill_to_lines": ["Acme Retail UK Ltd", "London"],
        "line_items": [
            item("Ergonomic chairs", 4, 189.00),
            item("Desk lamps", 4, 32.50),
        ],
        "tax_line": "VAT (20%)",
        "tax_rate": 0.20,
    },
    {
        "name": "05-marlow-due-before-issue",
        "expected_status": "needs_review",
        "vendor_name": "Marlow & Finch Consulting",
        "vendor_address": ["3 Bridge Street", "Bristol BS1 2AA"],
        "tax_label": "VAT No",
        "vendor_tax_id": "GB 510 9983 22",
        "invoice_number": "MF-0091",
        "issue_date": "2026-11-28",
        "issue_date_text": "2026-11-28",
        "due_date": "2026-10-28",
        "due_date_text": "2026-10-28",
        "po_number": "PO-90017",
        "currency": "GBP",
        "bill_to_lines": ["Acme Retail UK Ltd", "London"],
        "line_items": [item("Process review workshop", 2, 1400.00)],
        "tax_line": "VAT (20%)",
        "tax_rate": 0.20,
    },
]


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    EXPECTED.mkdir(parents=True, exist_ok=True)
    for inv in INVOICES:
        subtotal = round(sum(i["amount"] for i in inv["line_items"]), 2)
        tax = round(subtotal * inv["tax_rate"], 2)
        total = round(subtotal + tax, 2)
        inv.update(
            subtotal=subtotal,
            tax=tax,
            printed_total=round(total + inv.get("printed_total_delta", 0.0), 2),
        )
        draw(SAMPLES / f"{inv['name']}.pdf", inv)

        expected = {
            "status": inv["expected_status"],
            "fields": {
                "vendor_name": inv["vendor_name"],
                "vendor_tax_id": inv.get("vendor_tax_id"),
                "invoice_number": inv.get("invoice_number"),
                "issue_date": inv["issue_date"],
                "due_date": inv["due_date"],
                "currency": inv["currency"],
                "po_number": inv.get("po_number"),
                "bill_to": inv["bill_to_lines"][0],
                "subtotal": subtotal,
                "tax": tax,
                "total": inv["printed_total"],
                "line_items": inv["line_items"],
            },
        }
        (EXPECTED / f"{inv['name']}.json").write_text(
            json.dumps(expected, indent=2) + "\n"
        )
        print("wrote", inv["name"])


if __name__ == "__main__":
    main()
