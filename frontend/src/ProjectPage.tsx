import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useOutletContext } from "react-router";

import { api, type Project, type ProjectInput, type ProjectSettings, type Target } from "./api";
import { t } from "./i18n";
import { ProjectForm } from "./ProjectForm";
import { ReadRequests } from "./ReadRequests";
import { ErrorText } from "./shared";
import { TargetForm } from "./TargetForm";

/** Comprende un valore impostato tramite l'API e diverso da quelli proposti. */
function retentionChoices(current: number | null) {
  return [...new Set([30, 90, 180, 365, ...(current ? [current] : [])])].sort((a, b) => a - b);
}

function TargetItem({ projectId, target }: { projectId: string; target: Target }) {
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => api.removeTarget(projectId, target.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["projects"] }),
  });

  return (
    <li className="row">
      <div>
        <strong>{target.start_url}</strong>
        {target.purpose === "reconstruction" && <span className="badge">{t("Ricostruzione")}</span>}
        {target.purpose === "resource" && <span className="badge">{t("Servizio collegato")}</span>}
        {target.purpose === "login" && <span className="badge">{t("Sito di accesso")}</span>}
        {target.private_exception && <span className="badge">{t("Rete privata")}</span>}
        <p className="hint">{target.authorization_note}</p>
        {remove.isError && (
          <p role="alert" className="problem">
            {remove.error.message}
          </p>
        )}
      </div>
      <button
        className="secondary"
        disabled={remove.isPending}
        aria-label={t("Revoca {name}", { name: target.origin })}
        onClick={() => {
          if (window.confirm(t("Revocare l'autorizzazione per {origin}?", { origin: target.origin }))) remove.mutate();
        }}
      >
        {t("Revoca")}
      </button>
    </li>
  );
}

function ProjectDetails({ project }: { project: Project }) {
  const [editing, setEditing] = useState(false);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["projects"] });
  // L'API sostituisce tutte le impostazioni: quelle non modificate si rimandano uguali.
  const save = (changes: Partial<ProjectSettings>) =>
    api.updateProject(project.id, {
      name: project.name,
      description: project.description,
      writes_enabled: project.writes_enabled,
      retention_days: project.retention_days,
      ...changes,
    });
  const update = useMutation({
    mutationFn: (data: ProjectInput) => save(data),
    onSuccess: async () => {
      await refresh();
      setEditing(false);
    },
  });
  const writes = useMutation({
    mutationFn: (enabled: boolean) => save({ writes_enabled: enabled }),
    onSuccess: refresh,
  });
  const retention = useMutation({
    mutationFn: (days: number | null) => save({ retention_days: days }),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: () => api.deleteProject(project.id),
    onSuccess: async () => {
      await navigate("/");
      queryClient.removeQueries({ queryKey: ["projects", project.id] });
      await refresh();
    },
  });

  return (
    <>
      <section aria-labelledby="targets">
        <h2 id="targets">{t("Target autorizzati")}</h2>
        {project.targets.length === 0 ? (
          <p>{t("Nessun target. Aggiungine uno per poter avviare l'analisi.")}</p>
        ) : (
          <ul className="list">
            {project.targets.map((target) => (
              <TargetItem key={target.id} projectId={project.id} target={target} />
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby="new-target">
        <h2 id="new-target">{t("Aggiungi target")}</h2>
        <TargetForm projectId={project.id} />
      </section>
      <ReadRequests projectId={project.id} />
      <section aria-labelledby="manage">
        <h2 id="manage">{t("Gestione progetto")}</h2>
        <label className="check">
          <input
            type="checkbox"
            checked={project.writes_enabled}
            disabled={writes.isPending}
            onChange={(event) => {
              const enabled = event.target.checked;
              const question = t(
                "Permettere azioni con effetti? Ognuna richiederà comunque la tua approvazione. Usa solo un ambiente di test.",
              );
              if (!enabled || window.confirm(question)) writes.mutate(enabled);
            }}
          />
          {t("Consenti azioni con effetti, una approvazione alla volta")}
        </label>
        <ErrorText error={writes.error} />
        <label>
          {t("Elimina i dati raccolti")}
          <select
            value={project.retention_days ?? ""}
            disabled={retention.isPending}
            onChange={(event) => {
              const days = event.target.value ? Number(event.target.value) : null;
              const question =
                days &&
                t(
                  "Eliminare in automatico i dati dopo {days} giorni? Discovery, prove e Blueprint già più vecchi vengono eliminati entro un'ora. Non si può annullare.",
                  { days },
                );
              if (!question || window.confirm(question)) retention.mutate(days);
            }}
          >
            <option value="">{t("Mai")}</option>
            {retentionChoices(project.retention_days).map((days) => (
              <option key={days} value={days}>
                {t("Dopo {days} giorni", { days })}
              </option>
            ))}
          </select>
        </label>
        <p className="hint">
          {t("Vale per discovery, prove e per i Blueprint che le contengono. Gli elementi confermati o scartati da una persona restano, senza le prove eliminate.")}
        </p>
        <ErrorText error={retention.error} />
        {editing && (
          <ProjectForm
            initial={project}
            submitLabel={t("Salva")}
            pending={update.isPending}
            error={update.error}
            onSubmit={update.mutate}
          />
        )}
        {remove.isError && (
          <p role="alert" className="problem">
            {remove.error.message}
          </p>
        )}
        <div className="actions">
          <button
            className="secondary"
            onClick={() => {
              update.reset();
              setEditing(!editing);
            }}
          >
            {editing ? t("Annulla") : t("Modifica")}
          </button>
          <button
            className="danger"
            disabled={remove.isPending}
            onClick={() => {
              const question = t('Eliminare "{name}" e i suoi target? Non si può annullare.', {
                name: project.name,
              });
              if (window.confirm(question)) remove.mutate();
            }}
          >
            {t("Elimina progetto")}
          </button>
        </div>
      </section>
    </>
  );
}

export function ProjectPage() {
  return <ProjectDetails project={useOutletContext<Project>()} />;
}
