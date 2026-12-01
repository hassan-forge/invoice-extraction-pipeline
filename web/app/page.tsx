"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { StatusBadge } from "@/components/StatusBadge";
import { UploadBox } from "@/components/UploadBox";
import { api, money } from "@/lib/api";
import type { DocumentSummary, Stats } from "@/lib/types";

const TABS = [
  ["needs_review", "To review"],
  ["approved", "Approved"],
  ["rejected", "Rejected"],
  ["failed", "Failed"],
  ["", "All"],
] as const;

export default function Inbox() {
  const router = useRouter();
  const [tab, setTab] = useState<string>("");
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [d, s] = await Promise.all([api.list(tab || undefined), api.stats()]);
      setDocs(d);
      setStats(s);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [tab]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const rate = stats?.straight_through_rate;

  return (
    <>
      <div className="stats">
        <div className="card stat">
          <h2>Processed</h2>
          <div className="value">{stats?.processed ?? "–"}</div>
        </div>
        <div className="card stat">
          <h2>Approved with no person</h2>
          <div className="value">{rate == null ? "–" : `${Math.round(rate * 100)}%`}</div>
        </div>
        <div className="card stat">
          <h2>Waiting for review</h2>
          <div className="value">{stats?.by_status.needs_review ?? 0}</div>
        </div>
        <div className="card stat">
          <h2>Fixed by a reviewer</h2>
          <div className="value">{stats?.corrected_by_people ?? "–"}</div>
        </div>
      </div>

      <UploadBox onDone={refresh} />
      {error && <p className="err">{error}</p>}

      <section className="card">
        <div className="tabs">
          {TABS.map(([value, label]) => (
            <button
              key={value}
              className={`tab ${tab === value ? "active" : ""}`}
              onClick={() => setTab(value)}
            >
              {label}
              {value && stats?.by_status[value as keyof Stats["by_status"]]
                ? ` · ${stats.by_status[value as keyof Stats["by_status"]]}`
                : ""}
            </button>
          ))}
          <a className="tab" href="/api/exports.csv" style={{ marginLeft: "auto" }}>
            Download approved CSV
          </a>
        </div>
        <table>
          <thead>
            <tr>
              <th>Status</th>
              <th>Vendor</th>
              <th>Invoice #</th>
              <th className="num">Total</th>
              <th>Checks</th>
              <th>Decided by</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id} className="row" onClick={() => router.push(`/documents/${d.id}`)}>
                <td>
                  <StatusBadge status={d.status} />
                </td>
                <td>
                  <div>{d.vendor_name ?? "–"}</div>
                  <div className="note">{d.filename}</div>
                </td>
                <td className="mono">{d.invoice_number ?? <span className="err">missing</span>}</td>
                <td className="num">{money(d.total, d.currency)}</td>
                <td>
                  {d.status === "failed" ? (
                    <span className="err">{d.error}</span>
                  ) : d.errors + d.warnings === 0 ? (
                    <span className="note">all passed</span>
                  ) : (
                    <>
                      {d.errors > 0 && <span className="err">{d.errors} error{d.errors > 1 ? "s" : ""}</span>}
                      {d.errors > 0 && d.warnings > 0 && " · "}
                      {d.warnings > 0 && <span className="note">{d.warnings} warning{d.warnings > 1 ? "s" : ""}</span>}
                    </>
                  )}
                </td>
                <td className="note">{d.decided_by ?? "–"}</td>
              </tr>
            ))}
            {docs.length === 0 && (
              <tr>
                <td colSpan={6} className="note">
                  Nothing here. Drop a PDF above or load the samples.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </section>
    </>
  );
}
