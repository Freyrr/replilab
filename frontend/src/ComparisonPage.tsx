import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useOutletContext } from "react-router";

import { api, type Comparison, type Project, type Purpose, type Run } from "./api";
import { getLanguage, t, type Key } from "./i18n";
import { ErrorText, Loading } from "./shared";

const CATEGORIES: Record<string, Key> = {
  page: "Pagine",
  access: "Accesso",
  content: "Titoli",
  visual: "Aspetto",
  form: "Moduli",
  interaction: "Pulsanti",
  table: "Tabelle",
  list: "Ricerca, filtri e pagine",
  api: "API",
  workflow: "Processi",
};
const SEVERITY: Record<string, Key> = { high: "Alta", medium: "Media", low: "Bassa" };

function label(names: Record<string, Key>, value: string) {
  const name = names[value];
  return name ? t(name) : value;
}

const describe = (run: Run) =>
  `${run.target_origin}${run.role_label ? `, ${run.role_label}` : ""}, ${new Date(run.created_at).toLocaleString(getLanguage())}`;

function CompareForm({ project, runs }: { project: Project; runs: Run[] }) {
  const queryClient = useQueryClient();
  const usable = (purpose: Purpose) =>
    runs.filter((r) => r.target_purpose === purpose && r.status.startsWith("completed"));
  const sources = usable("source");
  const rebuilt = usable("reconstruction");
  const [source, setSource] = useState("");
  const [other, setOther] = useState("");
  const compare = useMutation({
    mutationFn: () =>
      api.compare(project.id, {
        source_run_id: source || sources[0]!.id,
        reconstruction_run_id: other || rebuilt[0]!.id,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["comparisons", project.id] }),
  });

  if (sources.length === 0 || rebuilt.length === 0) {
    return (
      <p>
        {t("Servono una discovery completata dell'applicazione da analizzare e una della sua ricostruzione. Aggiungi la ricostruzione come target e analizzala con lo stesso ruolo.")}
      </p>
    );
  }
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        compare.mutate();
      }}
    >
      <label>
        {t("Sorgente")}
        <select value={source} onChange={(e) => setSource(e.target.value)}>
          {sources.map((run) => (
            <option key={run.id} value={run.id}>
              {describe(run)}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("Ricostruzione")}
        <select value={other} onChange={(e) => setOther(e.target.value)}>
          {rebuilt.map((run) => (
            <option key={run.id} value={run.id}>
              {describe(run)}
            </option>
          ))}
        </select>
      </label>
      <ErrorText error={compare.error} />
      <button disabled={compare.isPending}>{t("Confronta")}</button>
    </form>
  );
}

function Report({ comparison }: { comparison: Comparison }) {
  const { functional_pass_rate: rates, visual_similarity: visual } = comparison.metrics;
  return (
    <section aria-label={t("Risultato del confronto")}>
      <h2>
        {t("Confronto del {date}", {
          date: new Date(comparison.created_at).toLocaleString(getLanguage()),
        })}
      </h2>
      <dl>
        {Object.entries(rates).map(([category, rate]) => (
          <div key={category} className="row">
            <dt>{label(CATEGORIES, category)}</dt>
            <dd className={rate.passed === rate.total ? "ok" : "problem"}>
              {t("{passed} controlli su {total}", rate)}
            </dd>
          </div>
        ))}
        {visual.average !== null && (
          <div className="row">
            <dt>{t("Somiglianza visiva media")}</dt>
            <dd>{(visual.average * 100).toFixed(1)}%</dd>
          </div>
        )}
      </dl>
      <h3>{t("Correzioni proposte")}</h3>
      {comparison.corrective_tasks.length === 0 && <p>{t("Nessuna differenza nei controlli eseguiti.")}</p>}
      <ul className="list separated">
        {comparison.corrective_tasks.map((task) => (
          <li key={task.id}>
            <strong>{task.title}</strong>
            <span className="badge">{t("Gravità")}: {label(SEVERITY, task.severity)}</span>
            <ul>
              {task.criteria.map((criterion) => (
                <li key={criterion}>{criterion}</li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
      {comparison.warnings.length > 0 && (
        <details>
          <summary>
            {t("Limiti di questo confronto ({count})", { count: comparison.warnings.length })}
          </summary>
          <ul>
            {comparison.warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

export function ComparisonPage() {
  const project = useOutletContext<Project>();
  const runs = useQuery({ queryKey: ["runs", project.id], queryFn: () => api.listRuns(project.id) });
  const comparisons = useQuery({
    queryKey: ["comparisons", project.id],
    queryFn: () => api.listComparisons(project.id),
  });

  return (
    <>
      <section aria-labelledby="compare">
        <h2 id="compare">{t("Nuovo confronto")}</h2>
        <Loading pending={runs.isPending} error={runs.error} />
        {runs.data && <CompareForm project={project} runs={runs.data} />}
      </section>
      <Loading pending={comparisons.isPending} error={comparisons.error} />
      {comparisons.data?.map((item) => <Report key={item.id} comparison={item} />)}
    </>
  );
}
