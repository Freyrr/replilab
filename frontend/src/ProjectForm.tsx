import { useState, type FormEvent } from "react";

import type { ProjectInput } from "./api";
import { t } from "./i18n";

interface Props {
  initial?: ProjectInput;
  submitLabel: string;
  pending: boolean;
  error: Error | null;
  onSubmit: (data: ProjectInput) => void;
}

export function ProjectForm({ initial, submitLabel, pending, error, onSubmit }: Props) {
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit({ name, description });
  }

  return (
    <form onSubmit={submit}>
      <label>
        {t("Nome")}
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required />
      </label>
      <label>
        {t("Descrizione (facoltativa)")}
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          maxLength={2000}
          rows={2}
        />
      </label>
      {error && (
        <p role="alert" className="problem">
          {error.message}
        </p>
      )}
      <button disabled={pending}>{submitLabel}</button>
    </form>
  );
}
