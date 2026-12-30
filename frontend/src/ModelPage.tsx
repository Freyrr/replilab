import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useOutletContext } from "react-router";

import { api, contentUrl, type EntityField, type Finding, type Project, type ReviewInput } from "./api";
import { t, type Key } from "./i18n";
import { ErrorText, Loading, StatusBadge } from "./shared";

const KINDS: [string, Key][] = [
  ["feature", "Funzionalità"],
  ["use_case", "Casi d'uso"],
  ["business_rule", "Regole"],
  ["api_endpoint", "API"],
  ["entity", "Entità"],
  ["workflow", "Processi"],
  ["role", "Ruoli"],
  ["permission", "Permessi"],
];

function ReviewForm({ finding, onClose }: { finding: Finding; onClose: () => void }) {
  const project = useOutletContext<Project>();
  const queryClient = useQueryClient();
  const suggestion = finding.attributes.suggestion;
  const [name, setName] = useState(finding.name);
  const [description, setDescription] = useState(finding.description);
  const [note, setNote] = useState("");
  const review = useMutation({
    mutationFn: (decision: ReviewInput["decision"]) =>
      api.review({ finding_id: finding.id, version: finding.version, decision, name, description, note }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["findings", project.id] });
      onClose();
    },
  });

  return (
    <form
      className="request"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        review.mutate("verified");
      }}
    >
      {suggestion && (
        <p>
          {t("Proposta di {model}", { model: suggestion.model })}: <strong>{suggestion.name}</strong>. {suggestion.description}{" "}
          <button
            type="button"
            className="secondary"
            onClick={() => {
              setName(suggestion.name);
              setDescription(suggestion.description);
            }}
          >
            {t("Usa proposta")}
          </button>
        </p>
      )}
      <label>
        {t("Nome")}
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={300} required />
      </label>
      <label>
        {t("Descrizione")}
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          maxLength={5000}
          rows={3}
        />
      </label>
      <label>
        {t("Nota (facoltativa)")}
        <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000} />
      </label>
      <ErrorText error={review.error} />
      <div className="actions">
        <button disabled={review.isPending}>{t("Conferma")}</button>
        <button type="button" className="danger" onClick={() => review.mutate("rejected")}>
          {t("Rifiuta")}
        </button>
        {(finding.status === "verified" || finding.status === "rejected") && (
          <button type="button" className="secondary" onClick={() => review.mutate("reopened")}>
            {t("Riapri")}
          </button>
        )}
      </div>
    </form>
  );
}

function EntityFields({ fields }: { fields: EntityField[] }) {
  return (
    <div className="fields">
      <table>
        <thead>
          <tr>
            <th>{t("Campo")}</th>
            <th>{t("Tipo")}</th>
            <th>{t("Rimanda a")}</th>
            <th>{t("Origine")}</th>
          </tr>
        </thead>
        <tbody>
          {fields.map((field) => (
            <tr key={field.name}>
              <th scope="row">
                <code>{field.name}</code>
                {field.required && " *"}
                {field.label && <span className="hint"> {field.label}</span>}
              </th>
              <td>{field.values?.length ? field.values.join(", ") : field.types.join(", ")}</td>
              <td>
                {field.references}
                {field.references && field.many && ` (${t("più di uno")})`}
              </td>
              <td>
                <StatusBadge status={field.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint">{t("* obbligatorio")}</p>
    </div>
  );
}

function FindingItem({ finding }: { finding: Finding }) {
  const [editing, setEditing] = useState(false);
  return (
    <li>
      <div className="row">
        <div>
          <strong>{finding.name}</strong> <StatusBadge status={finding.status} />
          <p className="hint">{finding.description}</p>
        </div>
        <button
          className="secondary"
          aria-label={t("Valuta {name}", { name: finding.name })}
          onClick={() => setEditing(!editing)}
        >
          {editing ? t("Chiudi") : t("Valuta")}
        </button>
      </div>
      {editing && <ReviewForm key={finding.version} finding={finding} onClose={() => setEditing(false)} />}
      <details>
        <summary>{t("Dettagli ed evidenze ({count})", { count: finding.evidence.length })}</summary>
        <ul>
          {finding.evidence.map((id, index) => (
            <li key={id}>
              <a href={contentUrl(id)} target="_blank" rel="noreferrer">
                {t("Evidenza {number}", { number: index + 1 })}
              </a>
            </li>
          ))}
        </ul>
        {finding.kind === "entity" && Array.isArray(finding.attributes.attributes) ? (
          <EntityFields fields={finding.attributes.attributes as EntityField[]} />
        ) : (
          <pre>{JSON.stringify(finding.attributes, null, 2)}</pre>
        )}
      </details>
    </li>
  );
}

export function ModelPage() {
  const project = useOutletContext<Project>();
  const [kind, setKind] = useState("feature");
  const findings = useQuery({
    queryKey: ["findings", project.id],
    queryFn: () => api.listFindings(project.id),
  });
  const shown = findings.data?.filter((finding) => finding.kind === kind);

  return (
    <section aria-labelledby="model">
      <h2 id="model">{t("Modello ricostruito")}</h2>
      <Loading pending={findings.isPending} error={findings.error} />
      <label>
        {t("Tipo")}
        <select value={kind} onChange={(e) => setKind(e.target.value)}>
          {KINDS.map(([value, label]) => (
            <option key={value} value={value}>
              {t(label)} ({findings.data?.filter((f) => f.kind === value).length ?? 0})
            </option>
          ))}
        </select>
      </label>
      {shown?.length === 0 && <p>{t("Nessun elemento di questo tipo.")}</p>}
      <ul className="list separated">
        {shown?.map((finding) => <FindingItem key={finding.id} finding={finding} />)}
      </ul>
    </section>
  );
}
