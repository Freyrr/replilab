import type { FindingStatus } from "./api";

export function ErrorText({ error }: { error: Error | null }) {
  return error ? (
    <p role="alert" className="problem">
      {error.message}
    </p>
  ) : null;
}

const STATUS: Record<FindingStatus, string> = {
  observed: "Osservato",
  inferred: "Dedotto",
  hypothesis: "Ipotesi",
  verified: "Verificato",
  rejected: "Rifiutato",
};

export function StatusBadge({ status }: { status: FindingStatus }) {
  return <span className={`badge status-${status}`}>{STATUS[status]}</span>;
}

export function Loading({ pending, error }: { pending: boolean; error: Error | null }) {
  return pending ? <p>Caricamento…</p> : <ErrorText error={error} />;
}
