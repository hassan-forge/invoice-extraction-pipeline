const LABELS: Record<string, string> = {
  needs_review: "needs review",
  approved: "approved",
  rejected: "rejected",
  failed: "failed",
};

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge b-${status}`}>{LABELS[status] ?? status}</span>;
}
