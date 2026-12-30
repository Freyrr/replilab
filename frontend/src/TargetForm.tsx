import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api, type Purpose } from "./api";
import { t } from "./i18n";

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
        {t("URL iniziale")}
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
        {t("Viene autorizzato solo questo indirizzo: sottodomini e altre porte vanno aggiunti a parte. Se il sito usa API o script su un altro indirizzo, aggiungilo come servizio collegato. Se si accede da un altro indirizzo, aggiungilo come sito di accesso.")}
      </p>
      <label>
        {t("Ruolo del sito")}
        <select value={purpose} onChange={(e) => setPurpose(e.target.value as Purpose)}>
          <option value="source">{t("Applicazione da analizzare")}</option>
          <option value="reconstruction">{t("Ricostruzione da confrontare")}</option>
          <option value="resource">{t("Servizio collegato (API o CDN), non esplorato")}</option>
          <option value="login">{t("Sito di accesso (SSO), usato solo per entrare")}</option>
        </select>
      </label>
      <label>
        {t("Base dell'autorizzazione")}
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder={t("Es. sito di mia proprietà")}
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
          ? t("Confermo che l'applicazione usa questo servizio e che posso contattarlo durante l'analisi")
          : purpose === "login"
            ? t("Confermo di poter usare questo sito per accedere all'applicazione con il mio account")
            : t("Confermo di essere autorizzato ad analizzare questo sito")}
      </label>
      {add.isError && (
        <p role="alert" className="problem">
          {add.error.message}
        </p>
      )}
      <button disabled={add.isPending}>{add.isPending ? t("Verifica…") : t("Autorizza target")}</button>
    </form>
  );
}
