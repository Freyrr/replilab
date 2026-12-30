import type { FindingStatus } from "./api";
import { t, type Key } from "./i18n";

export function ErrorText({ error }: { error: Error | null }) {
  return error ? (
    <p role="alert" className="problem">
      {error.message}
    </p>
  ) : null;
}

const STATUS: Record<FindingStatus, Key> = {
  observed: "Osservato",
  inferred: "Dedotto",
  hypothesis: "Ipotesi",
  verified: "Verificato",
  rejected: "Rifiutato",
};

export function StatusBadge({ status }: { status: FindingStatus }) {
  return <span className={`badge status-${status}`}>{t(STATUS[status])}</span>;
}

export function Loading({ pending, error }: { pending: boolean; error: Error | null }) {
  return pending ? <p>{t("Caricamento…")}</p> : <ErrorText error={error} />;
}
