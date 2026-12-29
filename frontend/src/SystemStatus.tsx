import { useQuery } from "@tanstack/react-query";

import { fetchReadiness } from "./health";

const DATABASE = { ok: "Raggiungibile", unavailable: "Non raggiungibile" };
const MIGRATIONS = { ok: "Aggiornate", pending: "Da applicare", unknown: "Non verificabili" };

function Row({ label, value, ok }: { label: string; value: string; ok: boolean }) {
  return (
    <div className="row">
      <dt>{label}</dt>
      <dd className={ok ? "ok" : "problem"}>{value}</dd>
    </div>
  );
}

export function SystemStatus() {
  const readiness = useQuery({
    queryKey: ["readiness"],
    queryFn: fetchReadiness,
    refetchInterval: 10_000,
    retry: false,
  });

  return (
    <section aria-labelledby="system">
      <h2 id="system">Stato del sistema</h2>
      {readiness.isPending && <p>Verifica in corso…</p>}
      {readiness.isError && (
        <p role="alert" className="problem">
          API non raggiungibile. Nuovo tentativo automatico tra pochi secondi.
        </p>
      )}
      {readiness.isSuccess && (
        <dl>
          <Row label="API" value="Raggiungibile" ok />
          <Row
            label="Database"
            value={DATABASE[readiness.data.database]}
            ok={readiness.data.database === "ok"}
          />
          <Row
            label="Migrazioni"
            value={MIGRATIONS[readiness.data.migrations]}
            ok={readiness.data.migrations === "ok"}
          />
        </dl>
      )}
    </section>
  );
}
