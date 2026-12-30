import { t } from "./i18n";

export interface Readiness {
  status: "ok" | "degraded";
  database: "ok" | "unavailable";
  migrations: "ok" | "pending" | "unknown";
}

function isReadiness(value: unknown): value is Readiness {
  return (
    typeof value === "object" &&
    value !== null &&
    "status" in value &&
    "database" in value &&
    "migrations" in value
  );
}

/** Un 503 con corpo valido è uno stato da mostrare, non un errore di rete. */
export async function fetchReadiness(): Promise<Readiness> {
  const response = await fetch("/api/v1/health/ready");
  if (!response.ok && response.status !== 503) {
    throw new Error(t("Risposta inattesa: {status}", { status: response.status }));
  }
  const body: unknown = await response.json();
  if (!isReadiness(body)) throw new Error(t("Risposta non valida"));
  return body;
}
