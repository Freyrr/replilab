import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useOutletContext } from "react-router";

import { api, type Finding, type Project, type Relation } from "./api";
import { t } from "./i18n";
import { Loading } from "./shared";

const COLORS: Record<string, string> = {
  feature: "#0b57a4",
  api_endpoint: "#8a4b00",
  entity: "#14682f",
  workflow: "#7a2f8f",
};

function FindingGraph({ findings, relations }: { findings: Finding[]; relations: Relation[] }) {
  const container = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!container.current) return;
    let disposed = false;
    let destroy = () => {};
    const element = container.current;
    const nodes = findings.filter((f) => f.kind in COLORS && f.status !== "rejected");
    const ids = new Set(nodes.map((n) => n.id));
    void import("@antv/g6")
      .then(async ({ Graph }) => {
        if (disposed) return;
        const text = getComputedStyle(element).color;
        const graph = new Graph({
          container: element,
          autoFit: "view",
          animation: false,
          data: {
            nodes: nodes.map((n) => ({
              id: n.id,
              style: {
                size: 16,
                labelText: n.name,
                labelPlacement: "right",
                labelFontSize: 14,
                labelFill: text,
                fill: COLORS[n.kind],
              },
            })),
            edges: relations
              .filter((r) => ids.has(r.source_id) && ids.has(r.target_id))
              .map((r) => ({
                id: r.id,
                source: r.source_id,
                target: r.target_id,
                style: { endArrow: true, lineDash: r.status === "observed" ? 0 : 4 },
              })),
          },
          layout: { type: "dagre", rankdir: "LR", nodesep: 14, ranksep: 260 },
          behaviors: ["drag-canvas", "zoom-canvas", "drag-element"],
        });
        destroy = () => graph.destroy();
        await graph.render();
      })
      .catch(() => !disposed && setFailed(true));
    return () => {
      disposed = true;
      destroy();
    };
  }, [findings, relations]);

  return (
    <>
      {failed && <p className="problem">{t("Non è stato possibile disegnare il grafo.")}</p>}
      <div ref={container} className="canvas tall" role="img" aria-label={t("Grafo delle relazioni")} />
      <p className="hint">
        {t("Blu: funzionalità. Marrone: API. Verde: entità. Viola: processi. Tratteggio: relazione dedotta.")}
      </p>
    </>
  );
}

function ErDiagram({ projectId }: { projectId: string }) {
  const container = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const source = useQuery({ queryKey: ["er", projectId], queryFn: () => api.erDiagram(projectId) });

  useEffect(() => {
    if (!source.data || !container.current) return;
    let disposed = false;
    const element = container.current;
    void import("mermaid")
      .then(async ({ default: mermaid }) => {
        // "strict" impedisce che testi acquisiti dal sito diventino HTML attivo.
        const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: "strict",
          theme: dark ? "dark" : "default",
        });
        const { svg } = await mermaid.render("er-diagram", source.data);
        if (!disposed) element.innerHTML = svg;
      })
      .catch(() => !disposed && setFailed(true));
    return () => {
      disposed = true;
    };
  }, [source.data]);

  return (
    <>
      <Loading pending={source.isPending} error={source.error} />
      {failed && <pre>{source.data}</pre>}
      <div ref={container} className="diagram" role="img" aria-label={t("Diagramma entità-relazioni")} />
    </>
  );
}

function Bpmn({ workflow }: { workflow: Finding }) {
  const container = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const source = useQuery({
    queryKey: ["bpmn", workflow.id, workflow.version],
    queryFn: () => api.bpmn(workflow.id),
  });

  useEffect(() => {
    if (!source.data || !container.current) return;
    let disposed = false;
    let destroy = () => {};
    const element = container.current;
    void Promise.all([
      import("bpmn-js/lib/NavigatedViewer"),
      import("bpmn-js/dist/assets/diagram-js.css"),
    ])
      .then(async ([{ default: Viewer }]) => {
        if (disposed) return;
        const viewer = new Viewer({ container: element });
        destroy = () => viewer.destroy();
        await viewer.importXML(source.data);
        viewer.get<{ zoom: (mode: string, center: string) => void }>("canvas").zoom("fit-viewport", "auto");
      })
      .catch(() => !disposed && setFailed(true));
    return () => {
      disposed = true;
      destroy();
    };
  }, [source.data]);

  return (
    <>
      <h3>{workflow.name}</h3>
      <Loading pending={source.isPending} error={source.error} />
      {failed && <p className="problem">{t("Non è stato possibile disegnare il processo.")}</p>}
      <div ref={container} className="canvas paper" role="img" aria-label={workflow.name} />
      <a href={`/api/v1/workflows/${workflow.id}/diagram.bpmn`} download={`${workflow.name}.bpmn`}>
        {t("Scarica BPMN")}
      </a>
    </>
  );
}

export function DiagramsPage() {
  const project = useOutletContext<Project>();
  const findings = useQuery({
    queryKey: ["findings", project.id],
    queryFn: () => api.listFindings(project.id),
  });
  const relations = useQuery({
    queryKey: ["relations", project.id],
    queryFn: () => api.listRelations(project.id),
  });
  const workflows = findings.data?.filter((f) => f.kind === "workflow" && f.status !== "rejected");

  if (!findings.data || !relations.data) {
    return (
      <Loading
        pending={findings.isPending || relations.isPending}
        error={findings.error ?? relations.error}
      />
    );
  }
  if (findings.data.length === 0) return <p>{t("Nessun risultato: avvia una discovery.")}</p>;
  return (
    <>
      <section aria-labelledby="graph">
        <h2 id="graph">{t("Relazioni")}</h2>
        <FindingGraph findings={findings.data} relations={relations.data} />
      </section>
      <section aria-labelledby="er">
        <h2 id="er">{t("Entità")}</h2>
        <ErDiagram projectId={project.id} />
      </section>
      <section aria-labelledby="workflows">
        <h2 id="workflows">{t("Processi")}</h2>
        {workflows?.length === 0 && <p>{t("Nessun processo individuato.")}</p>}
        {workflows?.map((workflow) => <Bpmn key={workflow.id} workflow={workflow} />)}
      </section>
      <section aria-labelledby="files">
        <h2 id="files">File</h2>
        <ul>
          <li>
            <a href={`/api/v1/projects/${project.id}/openapi.yaml`} download="openapi.yaml">
              OpenAPI
            </a>
          </li>
          {["domain", "application", "shapes"].map((name) => (
            <li key={name}>
              <a href={`/api/v1/projects/${project.id}/ontology/${name}.ttl`} download={`${name}.ttl`}>
                {t("Ontologia")}: {name}.ttl
              </a>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
