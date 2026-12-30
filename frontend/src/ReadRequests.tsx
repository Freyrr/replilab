import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type ReadRequest } from "./api";
import { getLanguage, t } from "./i18n";
import { ErrorText, Loading } from "./shared";

function ReadRequestItem({ projectId, item }: { projectId: string; item: ReadRequest }) {
  const queryClient = useQueryClient();
  const decide = useMutation({
    mutationFn: () => api.decideRead(projectId, item.id, !item.approved),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["read-requests", projectId] }),
  });
  const last = item.history.at(-1);

  return (
    <li className="row">
      <div>
        <strong>POST {item.url}</strong>
        {item.approved && <span className="badge">{t("Sola lettura")}</span>}
        <p className="hint">
          {item.from_row
            ? t("Vista aprendo una riga dell'elenco in {page}", { page: item.page_url })
            : t("Vista aprendo {page}", { page: item.page_url })}
        </p>
        {last && (
          <p className="hint">
            {t(last.approved ? "Approvata da {user} il {date}" : "Revocata da {user} il {date}", {
              user: last.by,
              date: new Date(last.at).toLocaleString(getLanguage()),
            })}
          </p>
        )}
        <ErrorText error={decide.error} />
      </div>
      <button
        className="secondary"
        disabled={decide.isPending}
        aria-label={`${t(item.approved ? "Revoca" : "Approva")} ${item.url}`}
        onClick={() => {
          const question = t(
            "Confermi che POST {url} serve solo a leggere? Replilab non può verificarlo: se invece scrive, lo farà ogni volta che si apre una pagina. Usa solo un ambiente di test.",
            { url: item.url },
          );
          if (item.approved || window.confirm(question)) decide.mutate();
        }}
      >
        {item.approved ? t("Revoca") : t("Approva")}
      </button>
    </li>
  );
}

export function ReadRequests({ projectId }: { projectId: string }) {
  const requests = useQuery({
    queryKey: ["read-requests", projectId],
    queryFn: () => api.listReadRequests(projectId),
  });

  return (
    <section aria-labelledby="read-requests">
      <h2 id="read-requests">{t("Letture tramite POST")}</h2>
      <p className="hint">
        {t("Alcune applicazioni usano richieste POST anche solo per leggere. Replilab le blocca tutte. Qui trovi quelle partite aprendo le pagine e le righe degli elenchi: approva soltanto quelle che sai essere di sola lettura, poi ripeti la discovery.")}
      </p>
      {requests.data === undefined ? (
        <Loading pending={requests.isPending} error={requests.error} />
      ) : requests.data.length === 0 ? (
        <p>{t("Nessuna richiesta da valutare.")}</p>
      ) : (
        <ul className="list">
          {requests.data.map((item) => (
            <ReadRequestItem key={item.id} projectId={projectId} item={item} />
          ))}
        </ul>
      )}
    </section>
  );
}
