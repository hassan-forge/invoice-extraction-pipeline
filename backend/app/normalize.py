"""Turning printed numbers and dates into values, and back again.

Invoices print the same amount as 1,947.00, 1.947,00 or 1947. The parse functions read all of
them. The variant functions go the other way, so a value the model returned can be looked for in
the source text whatever format the vendor used.
"""

import re
from datetime import date, datetime

_CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₨": "PKR"}
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def parse_amount(text: str | None) -> float | None:
    if text is None:
        return None
    s = re.sub(r"[^\d,.\-]", "", str(text))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        # Whichever separator comes last is the decimal point.
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    elif "." in s and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")  # 2.100 with no decimals is European thousands
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def parse_date(text: str | None, slash_order: str = "DMY") -> str | None:
    """Return YYYY-MM-DD, or None when the text is not a date we can read without guessing."""
    if not text:
        return None
    s = text.strip().rstrip(".")
    for fmt in (
        "%Y-%m-%d",
        "%d.%m.%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%b %d %Y",
        "%d-%b-%Y",
    ):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        a, b, year = int(m[1]), int(m[2]), int(m[3])
        day, month = (a, b) if slash_order == "DMY" else (b, a)
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None
    return None


def currency_from_text(text: str) -> str | None:
    m = re.search(r"\bCurrency\s*:\s*([A-Z]{3})\b", text)
    if m:
        return m[1]
    for symbol, code in _CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code
    return None


def amount_variants(value: float) -> set[str]:
    us = f"{value:,.2f}"
    eu = us.replace(",", "_").replace(".", ",").replace("_", ".")
    plain = f"{value:.2f}"
    out = {us, eu, plain, plain.replace(".", ",")}
    if value == int(value):
        out |= {f"{int(value):,}", str(int(value))}
    return out


def date_variants(iso: str) -> set[str]:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return {iso}
    mon = _MONTHS[d.month - 1].title()
    full = d.strftime("%B")
    return {
        iso,
        f"{d.day:02d}.{d.month:02d}.{d.year}",
        f"{d.day}.{d.month}.{d.year}",
        f"{d.day:02d}/{d.month:02d}/{d.year}",
        f"{d.month:02d}/{d.day:02d}/{d.year}",
        f"{d.day} {mon} {d.year}",
        f"{d.day:02d} {mon} {d.year}",
        f"{d.day} {full} {d.year}",
        f"{mon} {d.day}, {d.year}",
        f"{full} {d.day}, {d.year}",
        f"{d.day:02d}-{mon}-{d.year}",
    }


def squash(text: str) -> str:
    """Lowercase letters and digits only, for comparing ids like 'GB 304 5521 87'."""
    return re.sub(r"[^0-9a-z]", "", text.lower())


def collapse(text: str) -> str:
    return " ".join(text.split()).lower()
