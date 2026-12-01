"use client";

import Link from "next/link";
import { use, useCallback, useEffect, useMemo, useState } from "react";
import { FieldsForm } from "@/components/FieldsForm";
import { StatusBadge } from "@/components/StatusBadge";
import { api } from "@/lib/api";
import { needles, split } from "@/lib/highlight";
import type { DocumentDetail, InvoiceFields } from "@/lib/types";

export default function ReviewPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [draft, setDraft] = useState<InvoiceFields | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");

  const load = useCallback(async () => {
    try {
      const d = await api.get(id);
      setDoc(d);
      setDraft(d.fields);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const parts = useMemo(() => split(doc?.text ?? "", needles(doc?.fields ?? null)), [doc]);

  async function act(task: () => Promise<DocumentDetail>) {
    setBusy(true);
    setError(null);
    try {
      const d = await task();
      setDoc(d);
      setDraft(d.fields);
      setReason("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (error && !doc) return <p className="err">{error}</p>;
  if (!doc) return <p className="muted">Loading…</p>;

  const open = doc.status === "needs_review";
  const dirty = JSON.stringify(draft) !== JSON.stringify(doc.fields);
  const errors = doc.issues.filter((i) => i.severity === "error");

  return (
    <>
      <p>
        <Link href="/" className="note">
          ← Inbox
        </Link>
      </p>
      <div className="detail-head">
        <h1>{doc.fields?.vendor_name ?? doc.filename}</h1>
        <StatusBadge status={doc.status} />
        <span className="note">
          {doc.filename} · {doc.pages ?? "?"} page{doc.pages === 1 ? "" : "s"} · read by {doc.model ?? "–"}
        </span>
        <a className="btn" href={`/api/documents/${doc.id}/file`} target="_blank" rel="noreferrer">
          Open original
        </a>
      </div>

      {doc.status === "failed" && <p className="err">{doc.error}</p>}

      <div className="review">
        <section className="card">
          <h2>Document text · highlighted values were found on the page</h2>
          <div className="source">
            {parts.map((p, i) => (p.hit ? <mark key={i}>{p.text}</mark> : <span key={i}>{p.text}</span>))}
          </div>
        </section>

        <section className="card">
          {!open && doc.decided_by && (
            <div className="decision">
              {doc.status === "approved" ? "Approved" : "Rejected"} by <strong>{doc.decided_by}</strong>
              {doc.decision_note ? ` · ${doc.decision_note}` : ""}
            </div>
          )}

          <h2>Checks</h2>
          {doc.issues.length === 0 ? (
            <p className="note">Every check passed.</p>
          ) : (
            <ul className="issues">
              {doc.issues.map((i, n) => (
                <li key={n} className={i.severity}>
                  {i.message}
                </li>
              ))}
            </ul>
          )}

          {draft && (
            <FieldsForm
              fields={draft}
              original={doc.extracted}
              issues={doc.issues}
              disabled={!open || busy}
              onChange={setDraft}
            />
          )}

          {open && (
            <>
              <div className="actions">
                <button
                  className="btn"
                  disabled={!dirty || busy}
                  onClick={() => act(() => api.save(doc.id, draft!))}
                >
                  Save and re-check
                </button>
                <button
                  className="btn primary"
                  disabled={dirty || busy || errors.length > 0}
                  title={errors.length ? "Fix the errors first, or approve with a reason" : ""}
                  onClick={() => act(() => api.approve(doc.id))}
                >
                  Approve
                </button>
              </div>
              <div className="actions">
                <input
                  placeholder="Reason (needed to reject, or to approve despite errors)"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
                {errors.length > 0 && (
                  <button
                    className="btn"
                    disabled={busy || dirty || reason.trim().length < 3}
                    onClick={() => act(() => api.approve(doc.id, reason))}
                  >
                    Approve anyway
                  </button>
                )}
                <button
                  className="btn danger"
                  disabled={busy || reason.trim().length < 3}
                  onClick={() => act(() => api.reject(doc.id, reason))}
                >
                  Reject
                </button>
              </div>
            </>
          )}
          {error && <p className="err">{error}</p>}
          {doc.corrected_fields.length > 0 && (
            <p className="note">Changed by a reviewer: {doc.corrected_fields.join(", ")}</p>
          )}
        </section>
      </div>
    </>
  );
}
