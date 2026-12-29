import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api, type Purpose } from "./api";

export function TargetForm({ projectId }: { projectId: string }) {
  const [url, setUrl] = useState("");
  const [note, setNote] = useState("");
  const [purpose, setPurpose] = useState<Purpose>("source");
  const [confirmed, setConfirmed] = useState(false);
  const queryClient = useQueryClient();
  const add = useMutation({
    mutationFn: () =>
      api.addTarget(projectId, {
        start_url: url.trim(),
        authorization_note: note,
        authorization_confirmed: confirmed,
        purpose,
      }),
    onSuccess: async () => {
      setUrl("");
      setNote("");
      setConfirmed(false);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    add.mutate();
  }

  return (
    <form onSubmit={submit}>
      <label>
        URL iniziale
        <input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://www.example.com"
          aria-describedby="url-help"
          maxLength={2000}
          required
        />
      </label>
      <p id="url-help" className="hint">
        Viene autorizzato solo questo indirizzo: sottodomini e altre porte vanno aggiunti a parte.
        Se il sito usa API o script su un altro indirizzo, aggiungilo come servizio collegato. Se
        si accede da un altro indirizzo, aggiungilo come sito di accesso.
      </p>
      <label>
        Ruolo del sito
        <select value={purpose} onChange={(e) => setPurpose(e.target.value as Purpose)}>
          <option value="source">Applicazione da analizzare</option>
          <option value="reconstruction">Ricostruzione da confrontare</option>
          <option value="resource">Servizio collegato (API o CDN), non esplorato</option>
          <option value="login">Sito di accesso (SSO), usato solo per entrare</option>
        </select>
      </label>
      <label>
        Base dell'autorizzazione
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Es. sito di mia proprietà"
          maxLength={500}
          required
        />
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)}
          required
        />
        {purpose === "resource"
          ? "Confermo che l'applicazione usa questo servizio e che posso contattarlo durante l'analisi"
          : purpose === "login"
            ? "Confermo di poter usare questo sito per accedere all'applicazione con il mio account"
            : "Confermo di essere autorizzato ad analizzare questo sito"}
      </label>
      {add.isError && (
        <p role="alert" className="problem">
          {add.error.message}
        </p>
      )}
      <button disabled={add.isPending}>{add.isPending ? "Verifica…" : "Autorizza target"}</button>
    </form>
  );
}
