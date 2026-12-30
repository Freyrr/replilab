import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router";

import { api, type Project, type Run, type RunStatus } from "./api";
import { getLanguage, t, type Key } from "./i18n";
import { ErrorText, Loading } from "./shared";

const STATUS: Record<RunStatus, Key> = {
  created: "Creata",
  queued: "In coda",
  running: "In esecuzione",
  waiting_for_human: "Attende te",
  synthesizing: "Analisi in corso",
  paused: "Sospesa",
  completed: "Completata",
  completed_with_gaps: "Completata con lacune",
  failed: "Interrotta da un errore",
  cancelled: "Annullata",
};
const WORKING: RunStatus[] = ["created", "queued", "running", "synthesizing"];
const FINISHED: RunStatus[] = ["completed", "completed_with_gaps", "failed", "cancelled"];

function StartForm({ project }: { project: Project }) {
  const queryClient = useQueryClient();
  const targets = project.targets.filter((item) => item.purpose !== "resource" && item.purpose !== "login");
  const [target, setTarget] = useState(targets[0]?.id ?? "");
  const [role, setRole] = useState("");
  const [pages, setPages] = useState(50);
  const [depth, setDepth] = useState(5);
  const start = useMutation({
    mutationFn: () =>
      api.startRun(project.id, {
        target_id: target,
        role_label: role,
        limits: { max_pages: pages, max_depth: depth },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["runs", project.id] }),
  });

  if (targets.length === 0) {
    return (
      <p>
        {t("Serve prima un target:")} <Link to="..">{t("aggiungilo al progetto")}</Link>.
      </p>
    );
  }
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        start.mutate();
      }}
    >
      <label>
        Target
        <select value={target} onChange={(e) => setTarget(e.target.value)}>
          {targets.map((item) => (
            <option key={item.id} value={item.id}>
              {item.origin}
              {item.purpose === "reconstruction" && ` (${t("ricostruzione")})`}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("Ruolo dell'account che userai (facoltativo)")}
        <input
          value={role}
          onChange={(e) => setRole(e.target.value)}
          maxLength={60}
          placeholder={t("Es. admin")}
        />
      </label>
      <div className="columns">
        <label>
          {t("Pagine al massimo")}
          <input
            type="number"
            min={1}
            max={500}
            value={pages}
            onChange={(e) => setPages(e.target.valueAsNumber)}
            required
          />
        </label>
        <label>
          {t("Profondità dei link")}
          <input
            type="number"
            min={0}
            max={20}
            value={depth}
            onChange={(e) => setDepth(e.target.valueAsNumber)}
            required
          />
        </label>
      </div>
      <ErrorText error={start.error} />
      <button disabled={start.isPending}>{t("Avvia discovery")}</button>
    </form>
  );
}

function HumanRequest({ run, onDone }: { run: Run; onDone: () => void }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const answer = useMutation({
    mutationFn: (data: Parameters<typeof api.answerRun>[1]) => api.answerRun(run.id, data),
    onSuccess: () => {
      setValues({});
      onDone();
    },
  });
  const request = run.human_request;
  if (!request) return null;

  return (
    <form
      className="request"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        answer.mutate({
          values: Object.fromEntries(request.fields.map((f) => [f.name, values[f.name] ?? ""])),
        });
      }}
    >
      <p>
        <strong>{request.message}</strong>
      </p>
      <p className="hint">
        {t(
          "I dati vengono inviati solo a {origin}, cifrati fino all'uso e poi cancellati. Usa un account di test.",
          { origin: new URL(request.form_action).origin },
        )}
      </p>
      {request.fields.map((field) => (
        <label key={field.name}>
          {field.label}
          <input
            type={field.type === "password" ? "password" : "text"}
            autoComplete="off"
            value={values[field.name] ?? ""}
            onChange={(e) => setValues({ ...values, [field.name]: e.target.value })}
            required
          />
        </label>
      ))}
      <ErrorText error={answer.error} />
      <div className="actions">
        <button disabled={answer.isPending}>{t("Invia")}</button>
        <button
          type="button"
          className="secondary"
          disabled={answer.isPending}
          onClick={() => answer.mutate({ skip: true })}
        >
          {t("Continua senza accesso")}
        </button>
      </div>
    </form>
  );
}

function UrlList({ runId }: { runId: string }) {
  const urls = useQuery({ queryKey: ["urls", runId], queryFn: () => api.listUrls(runId) });
  return (
    <>
      <Loading pending={urls.isPending} error={urls.error} />
      <ul className="list">
        {urls.data?.map((item) => (
          <li key={item.url} className="row">
            <span>{item.url}</span>
            <span className="hint">{item.detail ?? item.status}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

function RunCard({ run, projectId }: { run: Run; projectId: string }) {
  const queryClient = useQueryClient();
  const [showUrls, setShowUrls] = useState(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["runs", projectId] });
  const control = useMutation({
    mutationFn: (command: "pause" | "resume" | "cancel") => api.controlRun(run.id, command),
    onSuccess: refresh,
  });
  const revoke = useMutation({ mutationFn: () => api.revokeSession(run.id), onSuccess: refresh });
  const { done, pending, failed, skipped } = run.progress;

  return (
    <section aria-label={t("Discovery di {origin}", { origin: run.target_origin })}>
      <div className="row">
        <div>
          <strong>{run.target_origin}</strong>
          {run.role_label && <span className="badge">{run.role_label}</span>}
          {run.target_purpose === "reconstruction" && <span className="badge">{t("Ricostruzione")}</span>}
          <p className="hint">{new Date(run.created_at).toLocaleString(getLanguage())}</p>
        </div>
        <strong role="status">{t(run.stop_request ? "Arresto in corso…" : STATUS[run.status])}</strong>
      </div>
      <p>
        {t("{done} pagine visitate, {pending} in coda, {skipped} saltate, {failed} con errori", {
          done,
          pending,
          skipped,
          failed,
        })}
      </p>
      {run.error && <p className="problem">{run.error}</p>}
      {run.status === "waiting_for_human" && <HumanRequest run={run} onDone={refresh} />}
      {run.gaps.length > 0 && (
        <details>
          <summary>{t("Cosa non è stato esplorato ({count})", { count: run.gaps.length })}</summary>
          <ul>
            {run.gaps.map((gap) => (
              <li key={gap}>{gap}</li>
            ))}
          </ul>
        </details>
      )}
      <ErrorText error={control.error ?? revoke.error} />
      <div className="actions">
        {(run.status === "running" || run.status === "queued") && (
          <button className="secondary" onClick={() => control.mutate("pause")}>
            {t("Sospendi")}
          </button>
        )}
        {(run.status === "paused" || run.status === "failed") && (
          <button onClick={() => control.mutate("resume")}>{t("Riprendi")}</button>
        )}
        {!FINISHED.includes(run.status) && (
          <button className="danger" onClick={() => control.mutate("cancel")}>
            {t("Annulla")}
          </button>
        )}
        {run.has_session && !WORKING.includes(run.status) && (
          <button className="secondary" onClick={() => revoke.mutate()}>
            {t("Elimina sessione salvata")}
          </button>
        )}
        <button className="secondary" onClick={() => setShowUrls(!showUrls)}>
          {showUrls ? t("Nascondi indirizzi") : t("Mostra indirizzi")}
        </button>
      </div>
      {showUrls && <UrlList runId={run.id} />}
    </section>
  );
}

export function DiscoveryPage() {
  const project = useOutletContext<Project>();
  const runs = useQuery({
    queryKey: ["runs", project.id],
    queryFn: () => api.listRuns(project.id),
    refetchInterval: (query) =>
      query.state.data?.some((run) => WORKING.includes(run.status)) ? 1_500 : false,
  });
  const active = runs.data?.some((run) => !FINISHED.includes(run.status));

  return (
    <>
      <section aria-labelledby="new-run">
        <h2 id="new-run">{t("Nuova discovery")}</h2>
        {active ? <p>{t("C'è già una discovery aperta.")}</p> : <StartForm project={project} />}
      </section>
      <Loading pending={runs.isPending} error={runs.error} />
      {runs.data?.map((run) => <RunCard key={run.id} run={run} projectId={project.id} />)}
    </>
  );
}
