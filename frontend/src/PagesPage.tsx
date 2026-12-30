import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useOutletContext } from "react-router";

import { api, contentUrl, type Evidence, type Page, type Project, type Table } from "./api";
import { t, type Key } from "./i18n";
import { Loading } from "./shared";

const TYPES: Record<string, Key> = {
  dom_snapshot: "HTML",
  accessibility_snapshot: "Struttura accessibile",
  http_response: "Risposta API",
  user_interaction: "Interazione",
};

function EvidenceText({ evidence }: { evidence: Evidence }) {
  const [open, setOpen] = useState(false);
  const type = TYPES[evidence.evidence_type];
  const text = useQuery({
    queryKey: ["evidence", evidence.id],
    queryFn: () => api.evidenceText(evidence.id),
    enabled: open,
  });
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        {type ? t(type) : evidence.evidence_type}
        {evidence.evidence_type === "http_response" && `: ${evidence.excerpt}`}
      </summary>
      {open && <Loading pending={text.isPending} error={text.error} />}
      {text.data !== undefined && <pre>{text.data}</pre>}
    </details>
  );
}

export function TableSummary({ table }: { table: Table }) {
  return (
    <p>
      <strong>
        {t("Tabella")}
        {table.caption && `: ${table.caption}`}
      </strong>{" "}
      ({table.rows} {t(table.rows === 1 ? "riga" : "righe")}). {t("Colonne")}:{" "}
      {table.columns
        .map((c) => (c.label || t("senza titolo")) + (c.sortable ? ` (${t("ordinabile")})` : ""))
        .join(", ")}
    </p>
  );
}

function PageCard({ page }: { page: Page }) {
  const shot = page.evidence.find((e) => e.evidence_type === "screenshot" && !e.action_id);
  return (
    <section aria-label={page.url}>
      <h2>{page.heading || page.title || page.template}</h2>
      <p className="hint">
        {page.url} · HTTP {page.status_code}
        {page.login_required && ` · ${t("richiede l'accesso")}`}
        {page.authenticated && !page.login_required && ` · ${t("vista dopo l'accesso")}`}
      </p>
      {shot && (
        <a href={contentUrl(shot.id)} target="_blank" rel="noreferrer">
          <img className="shot" src={contentUrl(shot.id)} alt={t("Schermata di {url}", { url: page.url })} loading="lazy" />
        </a>
      )}
      {page.components.tables?.map((table) => <TableSummary key={table.selector} table={table} />)}
      {page.evidence
        .filter((e) => e.evidence_type !== "screenshot")
        .map((e) => (
          <EvidenceText key={e.id} evidence={e} />
        ))}
    </section>
  );
}

export function PagesPage() {
  const project = useOutletContext<Project>();
  const pages = useQuery({
    queryKey: ["pages", project.id],
    queryFn: () => api.listPages(project.id),
  });
  const [filter, setFilter] = useState("");
  const shown = pages.data?.filter((p) =>
    `${p.url} ${p.heading}`.toLowerCase().includes(filter.toLowerCase()),
  );

  return (
    <>
      <Loading pending={pages.isPending} error={pages.error} />
      {pages.data?.length === 0 && <p>{t("Nessuna pagina: avvia una discovery.")}</p>}
      {pages.data && pages.data.length > 0 && (
        <label>
          {t("Filtra {count} pagine", { count: pages.data.length })}
          <input value={filter} onChange={(e) => setFilter(e.target.value)} />
        </label>
      )}
      {shown?.map((page) => <PageCard key={page.id} page={page} />)}
    </>
  );
}
