import { useQuery } from "@tanstack/react-query";

import { fetchReadiness } from "./health";
import { t } from "./i18n";

const DATABASE = { ok: "Raggiungibile", unavailable: "Non raggiungibile" } as const;
const MIGRATIONS = { ok: "Aggiornate", pending: "Da applicare", unknown: "Non verificabili" } as const;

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
      <h2 id="system">{t("Stato del sistema")}</h2>
      {readiness.isPending && <p>{t("Verifica in corso…")}</p>}
      {readiness.isError && (
        <p role="alert" className="problem">
          {t("API non raggiungibile. Nuovo tentativo automatico tra pochi secondi.")}
        </p>
      )}
      {readiness.isSuccess && (
        <dl>
          <Row label="API" value={t("Raggiungibile")} ok />
          <Row
            label="Database"
            value={t(DATABASE[readiness.data.database])}
            ok={readiness.data.database === "ok"}
          />
          <Row
            label={t("Migrazioni")}
            value={t(MIGRATIONS[readiness.data.migrations])}
            ok={readiness.data.migrations === "ok"}
          />
        </dl>
      )}
    </section>
  );
}
