"use client";

import { useRef, useState } from "react";
import { api } from "@/lib/api";

export function UploadBox({ onDone }: { onDone: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function run(task: () => Promise<{ status: string; duplicate_upload?: boolean }[]>) {
    setBusy(true);
    setMessage(null);
    try {
      const docs = await task();
      const review = docs.filter((d) => d.status === "needs_review").length;
      const dupes = docs.filter((d) => d.duplicate_upload).length;
      setMessage(
        `${docs.length} processed, ${review} need review` +
          (dupes ? `, ${dupes} already uploaded before` : ""),
      );
      onDone();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="upload-row">
      <div
        className={`drop ${over ? "over" : ""}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          if (e.dataTransfer.files.length) run(() => api.upload(e.dataTransfer.files));
        }}
      >
        <strong>{busy ? "Processing…" : "Drop invoice PDFs here"}</strong>
        <div className="note">or click to choose files · PDF or .txt, up to 10 MB</div>
        {message && <div className="note" style={{ marginTop: "0.4rem" }}>{message}</div>}
        <input
          ref={input}
          type="file"
          accept=".pdf,.txt"
          multiple
          hidden
          onChange={(e) => {
            if (e.target.files?.length) run(() => api.upload(e.target.files!));
            e.target.value = "";
          }}
        />
      </div>
      <button className="btn" disabled={busy} onClick={() => run(api.loadSamples)}>
        Load the 5 sample invoices
      </button>
    </div>
  );
}
