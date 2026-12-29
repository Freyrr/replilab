import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type ReadRequest } from "./api";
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
        {item.approved && <span className="badge">Sola lettura</span>}
        <p className="hint">
          Vista aprendo {item.from_row && "una riga dell'elenco in "}
          {item.page_url}
        </p>
        {last && (
          <p className="hint">
            {last.approved ? "Approvata" : "Revocata"} da {last.by} il{" "}
            {new Date(last.at).toLocaleString("it-IT")}
          </p>
        )}
        <ErrorText error={decide.error} />
      </div>
      <button
        className="secondary"
        disabled={decide.isPending}
        aria-label={`${item.approved ? "Revoca" : "Approva"} ${item.url}`}
        onClick={() => {
          const question =
            `Confermi che POST ${item.url} serve solo a leggere? Replilab non può verificarlo: ` +
            "se invece scrive, lo farà ogni volta che si apre una pagina. Usa solo un ambiente " +
            "di test.";
          if (item.approved || window.confirm(question)) decide.mutate();
        }}
      >
        {item.approved ? "Revoca" : "Approva"}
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
      <h2 id="read-requests">Letture tramite POST</h2>
      <p className="hint">
        Alcune applicazioni usano richieste POST anche solo per leggere. Replilab le blocca tutte.
        Qui trovi quelle partite aprendo le pagine e le righe degli elenchi: approva soltanto quelle
        che sai essere di sola lettura, poi ripeti la discovery.
      </p>
      {requests.data === undefined ? (
        <Loading pending={requests.isPending} error={requests.error} />
      ) : requests.data.length === 0 ? (
        <p>Nessuna richiesta da valutare.</p>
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
