import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router";

import { api, type ActionField, type Project, type UserAction } from "./api";
import { t, type Key } from "./i18n";
import { ErrorText, Loading } from "./shared";

const STATUS: Record<UserAction["status"], Key> = {
  candidate: "Da valutare",
  blocked: "Fermata: scrive dati",
  approved: "Approvata, in attesa",
  running: "In esecuzione",
  done: "Eseguita",
  failed: "Non riuscita",
  dismissed: "Ignorata",
};

// Tipi che il browser sa già controllare; gli altri restano testo libero.
const NATIVE = ["date", "datetime-local", "month", "week", "time", "number", "email", "tel", "url"];

function Field({
  field,
  value,
  onChange,
}: {
  field: ActionField;
  value: string;
  onChange: (value: string) => void;
}) {
  const name = field.label || field.name;
  if (field.custom || field.type === "file") {
    return <p className="hint">{t("«{name}» non si può compilare da qui.", { name })}</p>;
  }
  const choices = field.options.map((option, i) => (
    <option key={option} value={option}>
      {field.option_labels?.[i] || option}
    </option>
  ));
  if (field.type === "checkbox" && choices.length === 0) {
    return (
      <label>
        <input
          type="checkbox"
          checked={value === "true"}
          onChange={(e) => onChange(e.target.checked ? "true" : "")}
          required={field.required}
        />{" "}
        {name}
      </label>
    );
  }
  if (choices.length > 0 && !field.suggested && field.multiple) {
    return (
      <label>
        {name}
        <select
          multiple
          value={value ? value.split("\n") : []}
          onChange={(e) =>
            onChange(Array.from(e.target.selectedOptions, (o) => o.value).join("\n"))
          }
          required={field.required}
        >
          {choices}
        </select>
      </label>
    );
  }
  if (choices.length > 0 && !field.suggested) {
    return (
      <label>
        {name}
        <select value={value} onChange={(e) => onChange(e.target.value)} required={field.required}>
          <option value="">{t("Scegli…")}</option>
          {choices}
        </select>
      </label>
    );
  }
  const list = choices.length > 0 ? `valori-${field.name}` : undefined;
  return (
    <>
      <label>
        {name}
        <input
          type={NATIVE.includes(field.type) ? field.type : "text"}
          value={value}
          list={list}
          min={field.min ?? undefined}
          max={field.max ?? undefined}
          step={field.step ?? undefined}
          maxLength={field.max_length ?? undefined}
          onChange={(e) => onChange(e.target.value)}
          required={field.required}
        />
      </label>
      {list && <datalist id={list}>{choices}</datalist>}
    </>
  );
}

function ActionCard({ action, project }: { action: UserAction; project: Project }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState<Record<string, string>>({});
  const onSuccess = async () => {
    setOpen(false);
    await queryClient.invalidateQueries({ queryKey: ["actions", project.id] });
  };
  const approve = useMutation({
    mutationFn: () => api.approveAction(action.id, values),
    onSuccess,
  });
  const dismiss = useMutation({
    mutationFn: () => api.dismissAction(action.id),
    onSuccess,
  });
  const fields = action.fields.filter((field) => field.type !== "hidden");
  const decidable = action.status !== "approved" && action.status !== "running";

  return (
    <li>
      <div className="row">
        <div>
          <strong>{action.label}</strong>
          <p className="hint">
            {action.page_url}
            {action.endpoint && ` → ${action.method} ${action.endpoint}`}
          </p>
          {action.result.error && <p className="problem">{action.result.error}</p>}
        </div>
        <span className={`badge status-${action.status}`}>{t(STATUS[action.status])}</span>
      </div>
      {decidable && (
        <div className="actions">
          <button
            className="secondary"
            disabled={!project.writes_enabled}
            aria-label={t("Prepara {name}", { name: action.label })}
            onClick={() => setOpen(!open)}
          >
            {open ? t("Chiudi") : action.status === "done" ? t("Esegui di nuovo") : t("Esegui…")}
          </button>
          {action.status !== "done" && action.status !== "dismissed" && (
            <button className="secondary" onClick={() => dismiss.mutate()}>
              {t("Ignora")}
            </button>
          )}
        </div>
      )}
      {open && (
        <form
          className="request"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            approve.mutate();
          }}
        >
          <p>
            {t(
              "Verrà premuto «{name}» sul sito reale. L'approvazione vale per una sola esecuzione.",
              { name: action.label },
            )}
          </p>
          {fields.map((field) => (
            <Field
              key={field.name}
              field={field}
              value={values[field.name] ?? ""}
              onChange={(value) => setValues({ ...values, [field.name]: value })}
            />
          ))}
          <button disabled={approve.isPending}>{t("Approva ed esegui")}</button>
        </form>
      )}
      <ErrorText error={approve.error ?? dismiss.error} />
    </li>
  );
}

export function ActionsPage() {
  const project = useOutletContext<Project>();
  const actions = useQuery({
    queryKey: ["actions", project.id],
    queryFn: () => api.listActions(project.id),
    refetchInterval: (query) =>
      query.state.data?.some((a) => a.status === "approved" || a.status === "running")
        ? 1_500
        : false,
  });

  return (
    <section aria-labelledby="actions">
      <h2 id="actions">{t("Azioni trovate")}</h2>
      {!project.writes_enabled && (
        <p>
          {t("Le azioni con effetti sono disattivate. Puoi consentirle nella scheda")}{" "}
          <Link to="..">{t("Progetto")}</Link>.
        </p>
      )}
      <Loading pending={actions.isPending} error={actions.error} />
      {actions.data?.length === 0 && <p>{t("Nessuna azione: avvia una discovery.")}</p>}
      <ul className="list separated">
        {actions.data?.map((action) => (
          <ActionCard key={action.id} action={action} project={project} />
        ))}
      </ul>
    </section>
  );
}
