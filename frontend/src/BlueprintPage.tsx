import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useOutletContext } from "react-router";

import { api, type Project, type Ratio } from "./api";
import { getLanguage, t, type Key } from "./i18n";
import { ErrorText, Loading } from "./shared";

const METRICS: [string, Key][] = [
  ["page_coverage", "Pagine visitate"],
  ["page_type_coverage", "Tipi di pagina visitati"],
  ["interaction_coverage", "Azioni eseguite"],
  ["feature_coverage", "Funzionalità osservate"],
  ["evidence_coverage", "Elementi con evidenze"],
  ["api_observation_coverage", "API viste più di una volta"],
  ["workflow_coverage", "Transizioni osservate"],
  ["review_coverage", "Elementi verificati da una persona"],
];

export function BlueprintPage() {
  const project = useOutletContext<Project>();
  const queryClient = useQueryClient();
  const coverage = useQuery({
    queryKey: ["coverage", project.id],
    queryFn: () => api.coverage(project.id),
  });
  const blueprints = useQuery({
    queryKey: ["blueprints", project.id],
    queryFn: () => api.listBlueprints(project.id),
  });
  const create = useMutation({
    mutationFn: () => api.createBlueprint(project.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["blueprints", project.id] }),
  });

  return (
    <>
      <section aria-labelledby="coverage">
        <h2 id="coverage">{t("Copertura")}</h2>
        <Loading pending={coverage.isPending} error={coverage.error} />
        {coverage.data && (
          <dl>
            {METRICS.map(([key, label]) => {
              const metric = coverage.data[key] as Ratio;
              return (
                <div key={key} className="row">
                  <dt>{t(label)}</dt>
                  <dd>
                    {metric.ratio === null
                      ? t("Nessun dato")
                      : t("{value} su {total} ({percent}%)", {
                          value: metric.value,
                          total: metric.total,
                          percent: Math.round(metric.ratio * 100),
                        })}
                  </dd>
                </div>
              );
            })}
          </dl>
        )}
      </section>
      <section aria-labelledby="blueprints">
        <h2 id="blueprints">Reconstruction Blueprint</h2>
        <ErrorText error={create.error} />
        <button disabled={create.isPending} onClick={() => create.mutate()}>
          {create.isPending ? t("Generazione…") : t("Genera nuova versione")}
        </button>
        <Loading pending={blueprints.isPending} error={blueprints.error} />
        <ul className="list separated">
          {blueprints.data?.map((item) => (
            <li key={item.id}>
              <div className="row">
                <div>
                  <strong>{t("Versione {number}", { number: item.number })}</strong>
                  <p className="hint">
                    {new Date(item.created_at).toLocaleString(getLanguage())} ·{" "}
                    {t("{files} file, {evidence} evidenze", item.summary)}
                  </p>
                  <p className={item.valid ? "ok" : "problem"}>
                    {item.valid ? t("Controlli superati") : item.problems.join("; ")}
                  </p>
                </div>
                <a href={`/api/v1/blueprints/${item.id}/export`} download>
                  {t("Scarica ZIP")}
                </a>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
