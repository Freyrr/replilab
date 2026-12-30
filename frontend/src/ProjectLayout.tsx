import { useQuery } from "@tanstack/react-query";
import { NavLink, Link, Outlet, useParams } from "react-router";

import { api } from "./api";
import { t } from "./i18n";
import { Loading } from "./shared";

const SECTIONS = [
  ["", "Progetto"],
  ["discovery", "Discovery"],
  ["pages", "Pagine"],
  ["actions", "Azioni"],
  ["model", "Modello"],
  ["diagrams", "Diagrammi"],
  ["blueprint", "Blueprint"],
  ["comparison", "Confronto"],
] as const;

export function ProjectLayout() {
  const { id = "" } = useParams();
  const project = useQuery({
    queryKey: ["projects", id],
    queryFn: () => api.getProject(id),
    retry: false,
  });

  return (
    <>
      <p>
        <Link to="/" className="back">
          {t("← Tutti i progetti")}
        </Link>
      </p>
      <Loading pending={project.isPending} error={project.error} />
      {project.data && (
        <>
          <h1>{project.data.name}</h1>
          {project.data.description && <p className="description">{project.data.description}</p>}
          <div className="project">
            <nav aria-label={t("Sezioni del progetto")} className="tabs">
              {SECTIONS.map(([path, label]) => (
                <NavLink key={path} to={path} end={path === ""}>
                  {t(label)}
                </NavLink>
              ))}
            </nav>
            <div>
              <Outlet key={project.data.id} context={project.data} />
            </div>
          </div>
        </>
      )}
    </>
  );
}
