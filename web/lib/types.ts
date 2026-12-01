export type Status = "needs_review" | "approved" | "rejected" | "failed";

export interface LineItem {
  description: string;
  quantity: number | null;
  unit_price: number | null;
  amount: number | null;
}

export interface InvoiceFields {
  vendor_name: string | null;
  vendor_tax_id: string | null;
  invoice_number: string | null;
  issue_date: string | null;
  due_date: string | null;
  currency: string | null;
  po_number: string | null;
  bill_to: string | null;
  line_items: LineItem[];
  subtotal: number | null;
  tax: number | null;
  total: number | null;
}

export interface Issue {
  field: string | null;
  code: string;
  severity: "error" | "warning";
  message: string;
}

export interface DocumentSummary {
  id: string;
  filename: string;
  status: Status;
  error: string | null;
  vendor_name: string | null;
  invoice_number: string | null;
  total: number | null;
  currency: string | null;
  errors: number;
  warnings: number;
  corrected: number;
  decided_by: string | null;
  created_at: number;
  duplicate_upload?: boolean;
}

export interface DocumentDetail {
  id: string;
  filename: string;
  status: Status;
  error: string | null;
  pages: number | null;
  text: string | null;
  model: string | null;
  extracted: InvoiceFields | null;
  fields: InvoiceFields | null;
  issues: Issue[];
  corrected_fields: string[];
  decided_by: string | null;
  decision_note: string | null;
  created_at: number;
  decided_at: number | null;
}

export interface Stats {
  by_status: Partial<Record<Status, number>>;
  processed: number;
  straight_through: number;
  straight_through_rate: number | null;
  corrected_by_people: number;
}
