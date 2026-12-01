"use client";

import type { InvoiceFields, Issue, LineItem } from "@/lib/types";

type Key = Exclude<keyof InvoiceFields, "line_items">;

const FIELDS: { key: Key; label: string; wide?: boolean; number?: boolean }[] = [
  { key: "vendor_name", label: "Vendor", wide: true },
  { key: "invoice_number", label: "Invoice number" },
  { key: "vendor_tax_id", label: "Vendor tax / VAT ID" },
  { key: "issue_date", label: "Issue date (YYYY-MM-DD)" },
  { key: "due_date", label: "Due date (YYYY-MM-DD)" },
  { key: "currency", label: "Currency" },
  { key: "po_number", label: "PO number" },
  { key: "bill_to", label: "Bill to", wide: true },
  { key: "subtotal", label: "Subtotal", number: true },
  { key: "tax", label: "Tax", number: true },
  { key: "total", label: "Total", number: true },
];

function toNumber(v: string): number | null {
  if (v.trim() === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

export function FieldsForm({
  fields,
  original,
  issues,
  disabled,
  onChange,
}: {
  fields: InvoiceFields;
  original: InvoiceFields | null;
  issues: Issue[];
  disabled: boolean;
  onChange: (f: InvoiceFields) => void;
}) {
  function flag(key: string): string {
    const severities = issues.filter((i) => i.field === key).map((i) => i.severity);
    const edited = original && JSON.stringify(original[key as Key]) !== JSON.stringify(fields[key as Key]);
    return [
      severities.includes("error") ? "flag-error" : severities.includes("warning") ? "flag-warning" : "",
      edited ? "edited" : "",
    ].join(" ");
  }

  function setItem(i: number, patch: Partial<LineItem>) {
    const items = fields.line_items.map((li, j) => (j === i ? { ...li, ...patch } : li));
    onChange({ ...fields, line_items: items });
  }

  return (
    <>
      <div className="form">
        {FIELDS.map((f) => (
          <label key={f.key} className={f.wide ? "wide" : ""}>
            {f.label}
            <input
              className={flag(f.key)}
              disabled={disabled}
              inputMode={f.number ? "decimal" : undefined}
              value={fields[f.key] == null ? "" : String(fields[f.key])}
              onChange={(e) =>
                onChange({
                  ...fields,
                  [f.key]: f.number ? toNumber(e.target.value) : e.target.value || null,
                })
              }
            />
          </label>
        ))}
      </div>

      <h2 style={{ marginTop: "1.1rem" }}>Line items</h2>
      <table className="items">
        <thead>
          <tr>
            <th>Description</th>
            <th className="num">Qty</th>
            <th className="num">Unit</th>
            <th className="num">Amount</th>
          </tr>
        </thead>
        <tbody>
          {fields.line_items.map((li, i) => (
            <tr key={i}>
              <td>
                <input
                  disabled={disabled}
                  value={li.description}
                  onChange={(e) => setItem(i, { description: e.target.value })}
                />
              </td>
              {(["quantity", "unit_price", "amount"] as const).map((k) => (
                <td key={k} style={{ width: k === "quantity" ? 60 : 90 }}>
                  <input
                    className="num"
                    disabled={disabled}
                    value={li[k] == null ? "" : String(li[k])}
                    onChange={(e) => setItem(i, { [k]: toNumber(e.target.value) })}
                  />
                </td>
              ))}
            </tr>
          ))}
          {fields.line_items.length === 0 && (
            <tr>
              <td colSpan={4} className="note">
                No line items found.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </>
  );
}
