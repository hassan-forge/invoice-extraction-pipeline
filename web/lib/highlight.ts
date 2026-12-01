import type { InvoiceFields } from "./types";

// Where each extracted value appears in the source text, so a reviewer can see at a glance that
// a number came from the page. Mirrors the grounding check in backend/app/validation.py.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function amountVariants(v: number): string[] {
  const us = v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const eu = us.replace(/,/g, "_").replace(".", ",").replace(/_/g, ".");
  return [us, eu, v.toFixed(2)];
}

function dateVariants(iso: string): string[] {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return [iso];
  const [, y, mo, d] = m;
  const mon = MONTHS[Number(mo) - 1];
  return [iso, `${d}.${mo}.${y}`, `${d}/${mo}/${y}`, `${Number(d)} ${mon} ${y}`,
    `${d} ${mon} ${y}`, `${mon} ${Number(d)}, ${y}`];
}

export function needles(f: InvoiceFields | null): string[] {
  if (!f) return [];
  const out: string[] = [];
  for (const s of [f.vendor_name, f.invoice_number, f.vendor_tax_id, f.po_number, f.bill_to]) {
    if (s) out.push(s);
  }
  for (const d of [f.issue_date, f.due_date]) if (d) out.push(...dateVariants(d));
  for (const n of [f.subtotal, f.tax, f.total]) if (n != null) out.push(...amountVariants(n));
  for (const li of f.line_items) {
    for (const n of [li.unit_price, li.amount]) if (n != null) out.push(...amountVariants(n));
  }
  return out.filter((s) => s.length >= 2);
}

export function split(text: string, words: string[]): { text: string; hit: boolean }[] {
  if (!words.length) return [{ text, hit: false }];
  const escaped = [...new Set(words)]
    .sort((a, b) => b.length - a.length)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  // Lookarounds keep 0.00 from lighting up inside 1,850.00. They add no capture groups.
  const re = new RegExp(`(?<![\\w.,])(${escaped.join("|")})(?![\\w]|[.,]\\d)`, "g");
  // With one capturing group, split() puts the matches at the odd indexes.
  return text
    .split(re)
    .map((part, i) => ({ text: part, hit: i % 2 === 1 }))
    .filter((p) => p.text);
}
