import type { DocumentDetail, DocumentSummary, InvoiceFields, Stats } from "./types";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/${path}`, { cache: "no-store", ...init });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (body as { detail?: unknown }).detail;
    throw new Error(typeof detail === "string" ? detail : `HTTP ${res.status}`);
  }
  return body as T;
}

const REVIEWER = "reviewer";

function json(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "content-type": "application/json", "x-reviewer": REVIEWER },
    body: JSON.stringify(body),
  };
}

export const api = {
  stats: () => call<Stats>("stats"),
  list: (status?: string) =>
    call<DocumentSummary[]>(`documents${status ? `?status=${status}` : ""}`),
  get: (id: string) => call<DocumentDetail>(`documents/${id}`),
  upload: (files: FileList | File[]) => {
    const form = new FormData();
    for (const f of Array.from(files)) form.append("files", f);
    return call<DocumentSummary[]>("documents", { method: "POST", body: form });
  },
  loadSamples: () => call<DocumentSummary[]>("demo/samples", { method: "POST" }),
  save: (id: string, fields: InvoiceFields) =>
    call<DocumentDetail>(`documents/${id}/fields`, json("PUT", fields)),
  approve: (id: string, override_reason?: string) =>
    call<DocumentDetail>(`documents/${id}/approve`, json("POST", { override_reason })),
  reject: (id: string, reason: string) =>
    call<DocumentDetail>(`documents/${id}/reject`, json("POST", { reason })),
};

export function money(value: number | null, currency?: string | null): string {
  if (value == null) return "–";
  return `${currency ?? ""} ${value.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`.trim();
}
